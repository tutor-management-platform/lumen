from decimal import Decimal
from typing import Self

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.dashboard.application.dashboard import (
    Dashboard,
    DashboardDebt,
    DashboardHomework,
    DashboardLesson,
)
from lumen.finance.domain.balance import MonthlyFigure
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.shared.domain.ids import HomeworkId, LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.mixins import utcnow


class DashboardLessonResponse(BaseSchema):
    id: LessonId
    title: str | None
    description: str | None
    workspace_id: WorkspaceId | None
    workspace_name: str | None
    scheduled_start: UtcTimestamp
    duration_minutes: int
    status: LessonStatus
    meeting_url: str | None

    @classmethod
    def of(cls, item: DashboardLesson) -> Self:
        lesson = item.lesson
        return cls(
            id=lesson.id,
            title=lesson.title,
            description=lesson.description,
            workspace_id=lesson.workspace_id,
            workspace_name=item.workspace_name,
            scheduled_start=lesson.scheduled_start,
            duration_minutes=lesson.duration_minutes,
            status=lesson.status_at(utcnow()),
            meeting_url=lesson.meeting_url,
        )


class DashboardStudentResponse(BaseSchema):
    full_name: str
    photo_url: str | None


class DashboardHomeworkResponse(BaseSchema):
    id: HomeworkId
    title: str
    workspace_id: WorkspaceId
    workspace_name: str
    due_date: UtcTimestamp | None
    students: list[DashboardStudentResponse]
    to_review: int

    @classmethod
    def of(cls, item: DashboardHomework) -> Self:
        homework = item.homework
        return cls(
            id=homework.id,
            title=homework.title,
            workspace_id=homework.workspace_id,
            workspace_name=item.workspace_name,
            due_date=homework.due_date,
            students=[
                DashboardStudentResponse(full_name=student.full_name, photo_url=student.photo_url)
                for student in item.students
            ],
            to_review=item.to_review,
        )


class DashboardDebtResponse(BaseSchema):
    tutor_student_id: TutorStudentId
    full_name: str
    currency: str
    balance: Decimal

    @classmethod
    def of(cls, item: DashboardDebt) -> Self:
        return cls(
            tutor_student_id=item.balance.tutor_student_id,
            full_name=item.full_name,
            currency=item.balance.currency,
            balance=item.balance.balance,
        )


class DashboardMonthResponse(BaseSchema):
    currency: str
    earned: Decimal
    received: Decimal

    @classmethod
    def of(cls, figure: MonthlyFigure) -> Self:
        return cls(currency=figure.currency, earned=figure.earned, received=figure.received)


class DashboardResponse(BaseSchema):
    lessons: list[DashboardLessonResponse]
    homeworks: list[DashboardHomeworkResponse]
    debts: list[DashboardDebtResponse]
    month: list[DashboardMonthResponse]

    @classmethod
    def of(cls, dashboard: Dashboard) -> Self:
        return cls(
            lessons=[DashboardLessonResponse.of(item) for item in dashboard.lessons],
            homeworks=[DashboardHomeworkResponse.of(item) for item in dashboard.homeworks],
            debts=[DashboardDebtResponse.of(item) for item in dashboard.debts],
            month=[DashboardMonthResponse.of(figure) for figure in dashboard.month],
        )
