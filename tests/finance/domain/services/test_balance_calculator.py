from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.finance.domain.services import BalanceCalculator
from lumen.finance.domain.value_objects import Balance, Charge, PaymentTotal
from lumen.scheduling.application.dto import BillableLesson
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import WorkspaceMembership

START = datetime(2026, 11, 3, 17, 0, tzinfo=UTC)
PLN = Money(amount=Decimal("90.00"), currency="PLN")
EUR = Money(amount=Decimal("20.00"), currency="EUR")
WARSAW = ZoneInfo("Europe/Warsaw")


@pytest.fixture
def calculator() -> BalanceCalculator:
    return BalanceCalculator(WARSAW)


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


class TestChargesFor:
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

    def test_skips_an_excused_member(
        self, calculator, make_lesson, make_period, student, other_student
    ):
        lesson = make_lesson(excused=frozenset({student}))

        charges = calculator.charges(
            [lesson], [make_period(), make_period(tutor_student_id=other_student)]
        )

        assert [charge.tutor_student_id for charge in charges] == [other_student]

    def test_skips_a_member_added_after_the_start(self, calculator, make_lesson, make_period):
        assert (
            calculator.charges([make_lesson()], [make_period(added_at=START + timedelta(hours=1))])
            == []
        )

    def test_charges_a_member_added_exactly_at_the_start(
        self, calculator, make_lesson, make_period
    ):
        assert len(calculator.charges([make_lesson()], [make_period(added_at=START)])) == 1

    def test_skips_a_member_removed_before_the_start(self, calculator, make_lesson, make_period):
        removed = make_period(removed_at=START - timedelta(days=1))

        assert calculator.charges([make_lesson()], [removed]) == []

    def test_charges_a_member_removed_after_the_start(self, calculator, make_lesson, make_period):
        removed = make_period(removed_at=START + timedelta(hours=2))

        assert len(calculator.charges([make_lesson()], [removed])) == 1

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

    def test_skips_the_members_of_another_workspace(self, calculator, make_lesson, make_period):
        elsewhere = make_period(workspace_id=WorkspaceId(uuid4()))

        assert calculator.charges([make_lesson()], [elsewhere]) == []

    def test_keeps_the_currency_of_the_lesson(self, calculator, make_lesson, make_period):
        [charge] = calculator.charges([make_lesson(price=EUR)], [make_period()])

        assert charge.amount == EUR


class TestBalances:
    def make_charge(self, student, amount=PLN, charged_at=START) -> Charge:
        return Charge(
            lesson_id=LessonId(uuid4()),
            tutor_student_id=student,
            amount=amount,
            charged_at=charged_at,
        )

    def test_subtracts_the_charges_from_the_payments(self, calculator, student):
        charges = [self.make_charge(student), self.make_charge(student)]
        paid = PaymentTotal(
            tutor_student_id=student,
            currency="PLN",
            paid=Decimal("100.00"),
            last_paid_on=date(2026, 11, 5),
        )

        [row] = calculator.balances(charges, [paid])

        assert row == Balance(
            tutor_student_id=student,
            currency="PLN",
            charged=Decimal("180.00"),
            paid=Decimal("100.00"),
            last_charged_on=date(2026, 11, 3),
            last_paid_on=date(2026, 11, 5),
        )
        assert row.balance == Decimal("-80.00")

    def test_keeps_the_currencies_apart(self, calculator, student):
        charges = [self.make_charge(student), self.make_charge(student, amount=EUR)]

        rows = calculator.balances(charges, [])

        assert {(row.currency, row.balance) for row in rows} == {
            ("PLN", Decimal("-90.00")),
            ("EUR", Decimal("-20.00")),
        }

    def test_reports_a_prepayment_without_charges(self, calculator, student):
        paid = PaymentTotal(
            tutor_student_id=student,
            currency="EUR",
            paid=Decimal("50.00"),
            last_paid_on=date(2026, 11, 5),
        )

        [row] = calculator.balances([], [paid])

        assert row.balance == Decimal("50.00")
        assert row.last_charged_on is None

    def test_dates_the_last_charge_in_the_tutors_timezone(self, calculator, student):
        late_evening = datetime(2026, 11, 3, 23, 30, tzinfo=UTC)

        [row] = calculator.balances([self.make_charge(student, charged_at=late_evening)], [])

        assert row.last_charged_on == date(2026, 11, 4)

    def test_keeps_the_latest_charge_date(self, calculator, student):
        charges = [
            self.make_charge(student, charged_at=START + timedelta(days=2)),
            self.make_charge(student),
        ]

        [row] = calculator.balances(charges, [])

        assert row.last_charged_on == date(2026, 11, 5)

    def test_lists_the_largest_debt_first(self, calculator, student, other_student):
        charges = [
            self.make_charge(student),
            self.make_charge(other_student),
            self.make_charge(other_student),
        ]

        rows = calculator.balances(charges, [])

        assert [row.tutor_student_id for row in rows] == [other_student, student]
