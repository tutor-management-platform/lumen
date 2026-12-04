from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.finance.application.usecases import GetBalancesUseCase
from lumen.finance.domain.services import BalanceCalculator
from lumen.finance.domain.value_objects import PaymentTotal
from lumen.scheduling.application.dto import BillableLesson
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import WorkspaceMembership

START = datetime(2026, 11, 3, 17, 0, tzinfo=UTC)
WORKSPACE_ID = WorkspaceId(uuid4())


@pytest.fixture
def other_student() -> TutorStudentId:
    return TutorStudentId(uuid4())


@pytest.fixture
def get_billable_lessons() -> AsyncMock:
    lesson = BillableLesson(
        lesson_id=LessonId(uuid4()),
        workspace_id=WORKSPACE_ID,
        scheduled_start=START,
        price=Money(amount=Decimal("90.00"), currency="PLN"),
    )
    return AsyncMock(return_value=[lesson])


@pytest.fixture
def get_membership_history(tutor_student_id, other_student) -> AsyncMock:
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
    payment_repo, get_billable_lessons, get_membership_history, get_user
) -> GetBalancesUseCase:
    return GetBalancesUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


class TestGetBalances:
    async def test_balances_the_payments_against_the_charges(
        self, use_case, payment_repo, tutor_id, tutor_student_id, other_student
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

    async def test_reads_every_source_for_the_tutor(
        self, use_case, payment_repo, get_billable_lessons, get_membership_history, tutor_id
    ):
        await use_case(tutor_id)

        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_student.assert_awaited_once_with(tutor_id)

    async def test_narrows_to_one_roster_entry(self, use_case, tutor_id, tutor_student_id):
        rows = await use_case(tutor_id, tutor_student_id)

        assert [row.tutor_student_id for row in rows] == [tutor_student_id]
        assert rows[0].charged == Decimal("90.00")
