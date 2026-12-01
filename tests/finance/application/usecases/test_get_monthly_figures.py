from datetime import timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.finance.application.usecases import GetMonthlyFiguresUseCase
from lumen.finance.domain.services import BalanceCalculator
from lumen.finance.domain.value_objects import MonthTotal
from lumen.scheduling.application.dto import BillableLesson
from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import WorkspaceMembership

WORKSPACE_ID = WorkspaceId(uuid4())


@pytest.fixture
def start():
    return utcnow() - timedelta(hours=1)


@pytest.fixture
def get_billable_lessons(start) -> AsyncMock:
    lesson = BillableLesson(
        lesson_id=LessonId(uuid4()),
        workspace_id=WORKSPACE_ID,
        scheduled_start=start,
        price=Money(amount=Decimal("90.00"), currency="PLN"),
    )
    return AsyncMock(return_value=[lesson])


@pytest.fixture
def get_membership_history(tutor_student_id, start) -> AsyncMock:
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
    payment_repo, get_billable_lessons, get_membership_history, get_user
) -> GetMonthlyFiguresUseCase:
    return GetMonthlyFiguresUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


class TestGetMonthlyFigures:
    async def test_covers_the_requested_months_up_to_the_current_one(
        self, use_case, tutor, tutor_id
    ):
        figures = await use_case(tutor_id, 12)

        current = utcnow().astimezone(tutor.timezone).date().replace(day=1)
        assert len(figures) == 12
        assert figures[-1].month == current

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

    async def test_reads_payments_from_the_first_month_of_the_window(
        self, use_case, payment_repo, get_billable_lessons, get_membership_history, tutor_id
    ):
        figures = await use_case(tutor_id, 6)

        get_billable_lessons.assert_awaited_once_with(tutor_id)
        get_membership_history.assert_awaited_once_with(tutor_id)
        payment_repo.totals_by_month.assert_awaited_once_with(tutor_id, figures[0].month)
