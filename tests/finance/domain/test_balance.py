from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.finance.domain.balance import (
    Balance,
    BalanceCalculator,
    Charge,
    MonthlyFigure,
    MonthTotal,
    PaymentTotal,
)
from lumen.scheduling.application.billing import BillableLesson
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import WorkspaceMembership

START = datetime(2026, 11, 3, 17, 0, tzinfo=UTC)
PLN = Money(amount=Decimal("90.00"), currency="PLN")
EUR = Money(amount=Decimal("20.00"), currency="EUR")
WARSAW = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def calculator() -> BalanceCalculator:
    return BalanceCalculator()


@pytest.fixture
def workspace_id() -> WorkspaceId:
    return WorkspaceId(uuid4())


@pytest.fixture
def student() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def other_student() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def make_lesson(workspace_id):
    def build(**overrides) -> BillableLesson:
        defaults = {
            "lesson_id": LessonId(uuid4()),
            "workspace_id": workspace_id,
            "scheduled_start": START,
            "price": PLN,
        }
        return BillableLesson(**(defaults | overrides))

    return build


@pytest.fixture
def make_period(workspace_id, student):
    def build(**overrides) -> WorkspaceMembership:
        defaults = {
            "workspace_id": workspace_id,
            "tutor_student_id": student,
            "added_at": START - timedelta(days=30),
        }
        return WorkspaceMembership(**(defaults | overrides))

    return build


def make_charge(student, amount=PLN, charged_at=START) -> Charge:
    return Charge(
        lesson_id=LessonId(uuid4()),
        tutor_student_id=student,
        amount=amount,
        charged_at=charged_at,
    )


class TestChargesFor:
    # GIVEN a lesson in a workspace with two members
    # WHEN the charges are calculated
    # THEN each member is charged the full price at the start of the lesson
    def test_charges_every_member_the_full_price(
        self, calculator, make_lesson, make_period, student, other_student
    ):
        lesson = make_lesson()

        charges = calculator.charges(
            [lesson], [make_period(), make_period(tutor_student_id=other_student)]
        )

        assert charges == [
            Charge(
                lesson_id=lesson.lesson_id, tutor_student_id=member, amount=PLN, charged_at=START
            )
            for member in (student, other_student)
        ]

    # GIVEN a lesson with two members, one of whom is excused
    # WHEN the charges are calculated
    # THEN only the other member is charged
    def test_skips_an_excused_member(
        self, calculator, make_lesson, make_period, student, other_student
    ):
        lesson = make_lesson(excused=frozenset({student}))

        charges = calculator.charges(
            [lesson], [make_period(), make_period(tutor_student_id=other_student)]
        )

        assert [charge.tutor_student_id for charge in charges] == [other_student]

    # GIVEN a member who joined or left around the start of the lesson
    # WHEN the charges are calculated
    # THEN the lesson is charged only when it starts while the student is a member
    @pytest.mark.parametrize(
        ("period", "charged"),
        [
            ({"added_at": START + timedelta(hours=1)}, False),
            ({"added_at": START}, True),
            ({"removed_at": START - timedelta(days=1)}, False),
            ({"removed_at": START}, False),
            ({"removed_at": START + timedelta(hours=2)}, True),
        ],
        ids=["added-after", "added-at", "removed-before", "removed-at", "removed-after"],
    )
    def test_charges_only_inside_the_membership(
        self, calculator, make_lesson, make_period, period, charged
    ):
        assert bool(calculator.charges([make_lesson()], [make_period(**period)])) is charged

    # GIVEN a student who left the workspace and was added again
    # WHEN the lessons before, between and after are charged
    # THEN the lesson between the two memberships is free
    def test_charges_a_readded_member_only_inside_their_periods(
        self, calculator, make_lesson, make_period
    ):
        first = make_period(removed_at=START + timedelta(days=1))
        second = make_period(added_at=START + timedelta(days=5))
        lessons = [
            make_lesson(),
            make_lesson(scheduled_start=START + timedelta(days=3)),
            make_lesson(scheduled_start=START + timedelta(days=7)),
        ]

        charged = [charge.charged_at for charge in calculator.charges(lessons, [first, second])]

        assert charged == [START, START + timedelta(days=7)]

    # GIVEN a lesson and a member of another workspace
    # WHEN the charges are calculated
    # THEN nobody is charged
    def test_skips_the_members_of_another_workspace(self, calculator, make_lesson, make_period):
        elsewhere = make_period(workspace_id=WorkspaceId(uuid4()))

        assert calculator.charges([make_lesson()], [elsewhere]) == []

    # GIVEN a lesson with a price in EUR
    # WHEN the charges are calculated
    # THEN the charge is in EUR
    def test_keeps_the_currency_of_the_lesson(self, calculator, make_lesson, make_period):
        [charge] = calculator.charges([make_lesson(price=EUR)], [make_period()])

        assert charge.amount == EUR


class TestBalances:
    # GIVEN two charges of 90 PLN and one payment of 100 PLN
    # WHEN the balance is calculated
    # THEN it is -80 PLN and has the dates of the last charge and the last payment
    def test_subtracts_the_charges_from_the_payments(self, calculator, student):
        charges = [make_charge(student), make_charge(student)]
        paid = PaymentTotal(
            tutor_student_id=student,
            currency="PLN",
            paid=Decimal("100.00"),
            last_paid_on=date(2026, 11, 5),
        )

        [row] = calculator.balances(charges, [paid], WARSAW)

        assert row == Balance(
            tutor_student_id=student,
            currency="PLN",
            charged=Decimal("180.00"),
            paid=Decimal("100.00"),
            last_charged_on=date(2026, 11, 3),
            last_paid_on=date(2026, 11, 5),
        )
        assert row.balance == Decimal("-80.00")

    # GIVEN a charge in PLN and a charge in EUR for the same student
    # WHEN the balances are calculated
    # THEN there is one balance for each currency
    def test_keeps_the_currencies_apart(self, calculator, student):
        charges = [make_charge(student), make_charge(student, amount=EUR)]

        rows = calculator.balances(charges, [], WARSAW)

        assert {(row.currency, row.balance) for row in rows} == {
            ("PLN", Decimal("-90.00")),
            ("EUR", Decimal("-20.00")),
        }

    # GIVEN a payment of 50 EUR without charges
    # WHEN the balance is calculated
    # THEN it is 50 EUR and has no date of a last charge
    def test_reports_a_prepayment_without_charges(self, calculator, student):
        paid = PaymentTotal(
            tutor_student_id=student,
            currency="EUR",
            paid=Decimal("50.00"),
            last_paid_on=date(2026, 11, 5),
        )

        [row] = calculator.balances([], [paid], WARSAW)

        assert row.balance == Decimal("50.00")
        assert row.last_charged_on is None

    # GIVEN a charge late in the evening in UTC, already the next day in Warsaw
    # WHEN the balance is calculated for a tutor in Warsaw
    # THEN the last charge has the date in Warsaw
    def test_dates_the_last_charge_in_the_tutors_timezone(self, calculator, student):
        late_evening = datetime(2026, 11, 3, 23, 30, tzinfo=UTC)

        [row] = calculator.balances([make_charge(student, charged_at=late_evening)], [], WARSAW)

        assert row.last_charged_on == date(2026, 11, 4)

    # GIVEN two charges of a student, the later one first
    # WHEN the balance is calculated
    # THEN the last charge has the later date
    def test_keeps_the_latest_charge_date(self, calculator, student):
        charges = [
            make_charge(student, charged_at=START + timedelta(days=2)),
            make_charge(student),
        ]

        [row] = calculator.balances(charges, [], WARSAW)

        assert row.last_charged_on == date(2026, 11, 5)

    # GIVEN a student with one charge and a student with two charges
    # WHEN the balances are calculated
    # THEN the student with the larger debt comes first
    def test_lists_the_largest_debt_first(self, calculator, student, other_student):
        charges = [
            make_charge(student),
            make_charge(other_student),
            make_charge(other_student),
        ]

        rows = calculator.balances(charges, [], WARSAW)

        assert [row.tutor_student_id for row in rows] == [other_student, student]


class TestMonthWindow:
    # GIVEN a date in November
    # WHEN a window of three months is built
    # THEN it holds September, October and November
    def test_ends_with_the_current_month(self, calculator):
        window = calculator.month_window(datetime(2026, 11, 16, 12, 0, tzinfo=UTC), 3, WARSAW)

        assert window == [date(2026, 9, 1), date(2026, 10, 1), date(2026, 11, 1)]

    # GIVEN a date in February
    # WHEN a window of three months is built
    # THEN it starts in December of the previous year
    def test_crosses_the_year(self, calculator):
        window = calculator.month_window(datetime(2026, 2, 10, 12, 0, tzinfo=UTC), 3, WARSAW)

        assert window == [date(2025, 12, 1), date(2026, 1, 1), date(2026, 2, 1)]

    # GIVEN the last evening of the year in UTC, already January in Warsaw
    # WHEN a window of one month is built for a tutor in Warsaw
    # THEN it holds January of the new year
    def test_takes_the_month_in_the_tutors_timezone(self, calculator):
        new_year_in_warsaw = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)

        assert calculator.month_window(new_year_in_warsaw, 1, WARSAW) == [date(2027, 1, 1)]


class TestMonthly:
    MONTHS = (date(2026, 10, 1), date(2026, 11, 1))

    # GIVEN two charges and one payment in November
    # WHEN the figures for October and November are calculated
    # THEN November has the earned and the received amount, and October is empty
    def test_sets_the_earned_and_received_side_by_side(self, calculator, student):
        received = [MonthTotal(month=date(2026, 11, 1), currency="PLN", amount=Decimal("50.00"))]

        figures = calculator.monthly(
            [make_charge(student), make_charge(student)], received, self.MONTHS, WARSAW
        )

        assert figures == [
            MonthlyFigure(month=date(2026, 10, 1), currency="PLN"),
            MonthlyFigure(
                month=date(2026, 11, 1),
                currency="PLN",
                earned=Decimal("180.00"),
                received=Decimal("50.00"),
            ),
        ]

    # GIVEN a charge on the last evening of October in UTC, already November in Warsaw
    # WHEN the figures are calculated for a tutor in Warsaw
    # THEN the charge is earned in November
    def test_puts_a_charge_in_the_month_of_the_tutors_timezone(self, calculator, student):
        november_in_warsaw = datetime(2026, 10, 31, 23, 30, tzinfo=UTC)

        figures = calculator.monthly(
            [make_charge(student, charged_at=november_in_warsaw)], [], self.MONTHS, WARSAW
        )

        assert [figure.earned for figure in figures] == [Decimal(0), Decimal("90.00")]

    # GIVEN a charge in EUR and a charge in PLN in the same month
    # WHEN the figures are calculated
    # THEN there is one figure for each currency
    def test_keeps_the_currencies_apart(self, calculator, student):
        figures = calculator.monthly(
            [make_charge(student), make_charge(student, amount=EUR)], [], self.MONTHS[1:], WARSAW
        )

        assert [(figure.currency, figure.earned) for figure in figures] == [
            ("EUR", Decimal("20.00")),
            ("PLN", Decimal("90.00")),
        ]

    # GIVEN a charge in EUR a year before the window
    # WHEN the figures are calculated
    # THEN there are no figures for EUR
    def test_ignores_currencies_seen_only_outside_the_window(self, calculator, student):
        last_year = datetime(2025, 11, 3, 17, 0, tzinfo=UTC)

        figures = calculator.monthly(
            [make_charge(student, amount=EUR, charged_at=last_year)], [], self.MONTHS, WARSAW
        )

        assert figures == []
