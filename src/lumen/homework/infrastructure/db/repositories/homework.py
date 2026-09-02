from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.homework.domain.repositories import HomeworkRepository
from lumen.homework.infrastructure.db.mappers.homework import to_domain, to_model
from lumen.homework.infrastructure.db.models.homework import HomeworkModel
from lumen.shared.domain.ids import HomeworkId, UserId, WorkspaceId
from lumen.workspace.infrastructure.db.models.workspace import (
    WorkspaceMembershipModel,
    WorkspaceModel,
)


class SQLAlchemyHomeworkRepository(HomeworkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework | None:
        stmt = (
            select(HomeworkModel)
            .join(WorkspaceModel, WorkspaceModel.id == HomeworkModel.workspace_id)
            .where(HomeworkModel.id == homework_id)
            .where(WorkspaceModel.tutor_id == tutor_id)
        )
        result = (await self.session.execute(stmt)).first()
        if not result:
            return None

        return to_domain(result[0])

    async def get_all(
        self, tutor_id: UserId, workspace_id: WorkspaceId | None, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        stmt = (
            select(HomeworkModel)
            .join(WorkspaceModel, WorkspaceModel.id == HomeworkModel.workspace_id)
            .where(WorkspaceModel.tutor_id == tutor_id)
        )

        if workspace_id:
            stmt = stmt.where(HomeworkModel.workspace_id == workspace_id)

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        total_elements = (
            await self.session.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())
        stmt = stmt.limit(page.limit).offset(page.offset)

        result = await self.session.execute(stmt)
        content = [to_domain(row[0]) for row in result]

        return PageResponse.of(content, page, total_elements)

    async def get_all_for_student(
        self, student_id: UserId, workspace_id: WorkspaceId | None, status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        from lumen.student.infrastructure.db.models.tutor_student import TutorStudentModel

        stmt = (
            select(HomeworkModel)
            .join(WorkspaceModel, WorkspaceModel.id == HomeworkModel.workspace_id)
            .join(
                WorkspaceMembershipModel, WorkspaceMembershipModel.workspace_id == WorkspaceModel.id
            )
            .join(
                TutorStudentModel, TutorStudentModel.id == WorkspaceMembershipModel.tutor_student_id
            )
            .where(TutorStudentModel.student_id == student_id)
        )

        if workspace_id:
            stmt = stmt.where(HomeworkModel.workspace_id == workspace_id)

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        total_elements = (
            await self.session.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())
        stmt = stmt.limit(page.limit).offset(page.offset)

        result = await self.session.execute(stmt)
        content = [to_domain(row[0]) for row in result]

        return PageResponse.of(content, page, total_elements)

    async def save(self, homework: Homework) -> None:
        model = HomeworkModel(**to_model(homework))
        self.session.add(model)
        await self.session.flush()

    async def update(self, homework: Homework) -> None:
        model = HomeworkModel(**to_model(homework))
        await self.session.merge(model)
        await self.session.flush()

    async def delete(self, homework_id: HomeworkId) -> None:
        stmt = delete(HomeworkModel).where(HomeworkModel.id == homework_id)
        await self.session.execute(stmt)
        await self.session.flush()
