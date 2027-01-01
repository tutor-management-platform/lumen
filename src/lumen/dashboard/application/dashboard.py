from dataclasses import dataclass
from datetime import timedelta

from pydantic import BaseModel

from lumen.finance.application.balances import GetMoneySummaryUseCase
from lumen.finance.domain.balance import Balance, MonthlyFigure
from lumen.identity.application.users import UserSummary
from lumen.scheduling.application.lessons import GetLessonsUseCase
from lumen.scheduling.domain.lesson import Lesson
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.students import GetStudentSummariesUseCase
from lumen.workspace.application.workspaces import WorkspaceService
from lumen.workspace.domain.homework import Homework

MAX_STUDENTS_SHOWN = 3


class DashboardLesson(BaseModel):
    lesson: Lesson
    workspace_name: str | None


class DashboardHomework(BaseModel):
    homework: Homework
    workspace_name: str
    students: list[UserSummary]
    to_review: int


class DashboardDebt(BaseModel):
    balance: Balance
    full_name: str


class Dashboard(BaseModel):
    lessons: list[DashboardLesson]
    homeworks: list[DashboardHomework]
    debts: list[DashboardDebt]
    month: list[MonthlyFigure]


@dataclass(frozen=True, slots=True)
class GetDashboardUseCase:
    get_lessons: GetLessonsUseCase
    get_money: GetMoneySummaryUseCase
    get_students: GetStudentSummariesUseCase
    workspace_service: WorkspaceService

    async def __call__(self, tutor_id: UserId) -> Dashboard:
        now = utcnow()
        workspaces = await self.workspace_service.names(tutor_id)
        lessons = await self.get_lessons(
            tutor_id, now - timedelta(days=8), now + timedelta(days=14)
        )
        homeworks = await self.workspace_service.list_to_review(tutor_id)
        money = await self.get_money(tutor_id)
        debts = [row for row in money.balances if row.balance < 0]
        students = await self.get_students(
            [row.tutor_student_id for row in debts]
            + [
                student_id
                for item in homeworks
                for student_id in item.tutor_student_ids[:MAX_STUDENTS_SHOWN]
            ]
        )

        return Dashboard(
            lessons=[
                DashboardLesson(
                    lesson=lesson,
                    workspace_name=workspaces[lesson.workspace_id] if lesson.workspace_id else None,
                )
                for lesson in lessons
            ],
            homeworks=[
                DashboardHomework(
                    homework=item.homework,
                    workspace_name=workspaces[item.homework.workspace_id],
                    students=[
                        students[student_id]
                        for student_id in item.tutor_student_ids[:MAX_STUDENTS_SHOWN]
                    ],
                    to_review=len(item.tutor_student_ids),
                )
                for item in homeworks
            ],
            debts=[
                DashboardDebt(balance=row, full_name=students[row.tutor_student_id].full_name)
                for row in debts
            ],
            month=money.month,
        )
