from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.finance.application.balances import (
    GetBalancesUseCase,
    GetMoneySummaryUseCase,
    GetMonthlyFiguresUseCase,
)
from lumen.finance.domain.balance import BalanceCalculator, MonthTotal, PaymentTotal
from lumen.scheduling.application.billing import BillableLesson
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import WorkspaceMembership

START = datetime(2026, 11, 3, 17, 0, tzinfo=UTC)
WORKSPACE_ID = WorkspaceId(uuid4())


@pytest.fixture
def other_student() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def start():
    return utcnow() - timedelta(hours=1)


class TestGetBalances:
    @pytest.fixture
    def get_billable_lessons(self) -> AsyncMock:
        lesson = BillableLesson(
            lesson_id=LessonId(uuid4()),
            workspace_id=WORKSPACE_ID,
            scheduled_start=START,
            price=Money(amount=Decimal("90.00"), currency="PLN"),
        )
        return AsyncMock(return_value=[lesson])

    @pytest.fixture
    def get_membership_history(self, tutor_student_id, other_student) -> AsyncMock:
        return AsyncMock(
            return_value=[
                WorkspaceMembership(
                    workspace_id=WORKSPACE_ID,
                    tutor_student_id=member,
                    added_at=START - timedelta(days=7),
                )
                for member in (tutor_student_id, other_student)
            ]
        )

    @pytest.fixture
    def use_case(
        self, payment_repo, get_billable_lessons, get_membership_history, get_user
    ) -> GetBalancesUseCase:
        return GetBalancesUseCase(
            payment_repo,
            get_billable_lessons,
            get_membership_history,
            get_user,
            BalanceCalculator(),
        )

    # GIVEN a lesson of 90 PLN with two members, one of whom has paid 200 PLN
    # WHEN the tutor opens the balances
    # THEN the member without payments owes 90 PLN, and the other has 110 PLN left
    async def test_balances_the_payments_against_the_charges(
        self,
        use_case,
        payment_repo,
        get_billable_lessons,
        get_membership_history,
        tutor_id,
        tutor_student_id,
        other_student,
    ):
        payment_repo.totals_by_student.return_value = [
            PaymentTotal(
                tutor_student_id=tutor_student_id,
                currency="PLN",
                paid=Decimal("200.00"),
                last_paid_on=date(2026, 11, 5),
            )
        ]

        rows = await use_case(tutor_id)

        assert [(row.tutor_student_id, row.balance) for row in rows] == [
            (other_student, Decimal("-90.00")),
            (tutor_student_id, Decimal("110.00")),
        ]
        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_student.assert_awaited_once_with(tutor_id)

    # GIVEN a lesson of 90 PLN with two members
    # WHEN the balances are asked for one of them
    # THEN only this student is returned, charged 90 PLN
    async def test_narrows_to_one_roster_entry(self, use_case, tutor_id, tutor_student_id):
        rows = await use_case(tutor_id, tutor_student_id)

        assert [row.tutor_student_id for row in rows] == [tutor_student_id]
        assert rows[0].charged == Decimal("90.00")


class TestGetMonthlyFigures:
    @pytest.fixture
    def get_billable_lessons(self, start) -> AsyncMock:
        lesson = BillableLesson(
            lesson_id=LessonId(uuid4()),
            workspace_id=WORKSPACE_ID,
            scheduled_start=start,
            price=Money(amount=Decimal("90.00"), currency="PLN"),
        )
        return AsyncMock(return_value=[lesson])

    @pytest.fixture
    def get_membership_history(self, tutor_student_id, start) -> AsyncMock:
        return AsyncMock(
            return_value=[
                WorkspaceMembership(
                    workspace_id=WORKSPACE_ID,
                    tutor_student_id=member,
                    added_at=start - timedelta(days=7),
                )
                for member in (tutor_student_id, TutorStudentId(uuid4()))
            ]
        )

    @pytest.fixture
    def use_case(
        self, payment_repo, get_billable_lessons, get_membership_history, get_user
    ) -> GetMonthlyFiguresUseCase:
        return GetMonthlyFiguresUseCase(
            payment_repo,
            get_billable_lessons,
            get_membership_history,
            get_user,
            BalanceCalculator(),
        )

    # GIVEN a tutor with a lesson in the current month
    # WHEN the figures for 12 months are asked for
    # THEN there are 12 figures, and the last one is for the current month of the tutor
    async def test_covers_the_requested_months_up_to_the_current_one(
        self, use_case, tutor, tutor_id
    ):
        figures = await use_case(tutor_id, 12)

        current = utcnow().astimezone(tutor.timezone).date().replace(day=1)
        assert len(figures) == 12
        assert figures[-1].month == current

    # GIVEN a lesson with two members at 90 PLN and 100 PLN received this month
    # WHEN the figures for three months are asked for
    # THEN 180 PLN is earned in total, and 100 PLN is received in the last month
    async def test_sets_the_received_against_the_earned(
        self, use_case, payment_repo, tutor, tutor_id
    ):
        current = utcnow().astimezone(tutor.timezone).date().replace(day=1)
        payment_repo.totals_by_month.return_value = [
            MonthTotal(month=current, currency="PLN", amount=Decimal("100.00"))
        ]

        figures = await use_case(tutor_id, 3)

        assert sum(figure.earned for figure in figures) == Decimal("180.00")
        assert figures[-1].received == Decimal("100.00")

    # GIVEN a tutor with lessons and members
    # WHEN the figures for six months are asked for
    # THEN the payments are read from the first month of this window
    async def test_reads_payments_from_the_first_month_of_the_window(
        self, use_case, payment_repo, get_billable_lessons, get_membership_history, tutor_id
    ):
        figures = await use_case(tutor_id, 6)

        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_month.assert_awaited_once_with(tutor_id, figures[0].month)


# GIVEN a lesson at 90 PLN, and 40 PLN that its student has paid this month
# WHEN the money of the tutor is summed up
# THEN the balance and the current month use the same charges, which are read once
async def test_sums_up_the_balances_and_the_current_month(
    payment_repo, get_user, tutor, tutor_id, tutor_student_id
):
    now = utcnow()
    lesson = BillableLesson(
        lesson_id=LessonId(uuid4()),
        workspace_id=WORKSPACE_ID,
        scheduled_start=now,
        price=Money(amount=Decimal(90), currency="PLN"),
    )
    membership = WorkspaceMembership(
        workspace_id=WORKSPACE_ID,
        tutor_student_id=tutor_student_id,
        added_at=now - timedelta(days=7),
    )
    current = now.astimezone(tutor.timezone).date().replace(day=1)
    payment_repo.totals_by_student.return_value = [
        PaymentTotal(
            tutor_student_id=tutor_student_id,
            currency="PLN",
            paid=Decimal(40),
            last_paid_on=current,
        )
    ]
    payment_repo.totals_by_month.return_value = [
        MonthTotal(month=current, currency="PLN", amount=Decimal(40))
    ]
    get_billable_lessons = AsyncMock(return_value=[lesson])
    use_case = GetMoneySummaryUseCase(
        payment_repo,
        get_billable_lessons,
        AsyncMock(return_value=[membership]),
        get_user,
        BalanceCalculator(),
    )

    summary = await use_case(tutor_id)

    assert [row.balance for row in summary.balances] == [Decimal(-50)]
    [month] = summary.month
    assert (month.month, month.earned, month.received) == (current, Decimal(90), Decimal(40))
    get_billable_lessons.assert_awaited_once_with(tutor_id)
    payment_repo.totals_by_month.assert_awaited_once_with(tutor_id, current)
