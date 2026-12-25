from typing import Any

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.shared.domain.ids import (
    HomeworkAttachmentId,
    HomeworkId,
    MaterialId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)
from lumen.shared.pagination import PageRequest
from lumen.workspace.domain.attachment import HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.homework import Homework, HomeworkStatus, StudentHomework
from lumen.workspace.domain.ports import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
    HomeworkRepository,
)
from lumen.workspace.infrastructure.models import (
    HomeworkAttachmentModel,
    HomeworkMaterialModel,
    HomeworkModel,
    WorkspaceMembershipModel,
    WorkspaceModel,
)
from lumen.workspace.infrastructure.repositories.workspace import workspace_mapper


class HomeworkMapper(BaseMapper[Homework, HomeworkModel]):
    def __init__(self) -> None:
        super().__init__(Homework, HomeworkModel)

    def to_domain(self, model: HomeworkModel) -> Homework:
        return Homework(
            id=HomeworkId(model.id),
            workspace_id=WorkspaceId(model.workspace_id),
            title=model.title,
            description=model.description,
            due_date=model.due_date,
            status=HomeworkStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Homework) -> dict[str, Any]:
        return {
            "id": entity.id,
            "workspace_id": entity.workspace_id,
            "title": entity.title,
            "description": entity.description,
            "due_date": entity.due_date,
            "status": entity.status.value,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }


homework_mapper = HomeworkMapper()


class SQLAlchemyHomeworkRepository(HomeworkRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_for_tutor(self, tutor_id: UserId, homework_id: HomeworkId) -> Homework:
        model = await self.session.scalar(
            select(HomeworkModel)
            .join(WorkspaceModel, WorkspaceModel.id == HomeworkModel.workspace_id)
            .where(HomeworkModel.id == homework_id, WorkspaceModel.tutor_id == tutor_id)
        )
        if model is None:
            raise ResourceNotFoundError("Homework", homework_id)
        return homework_mapper.to_domain(model)

    async def get_for_student(
        self, tutor_student_ids: list[TutorStudentId], homework_id: HomeworkId
    ) -> StudentHomework:
        found = (
            await self.session.execute(
                select(HomeworkModel, WorkspaceModel, WorkspaceMembershipModel.tutor_student_id)
                .join(WorkspaceModel, WorkspaceModel.id == HomeworkModel.workspace_id)
                .join(
                    WorkspaceMembershipModel,
                    WorkspaceMembershipModel.workspace_id == WorkspaceModel.id,
                )
                .where(
                    HomeworkModel.id == homework_id,
                    WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids),
                    WorkspaceMembershipModel.removed_at.is_(None),
                )
            )
        ).first()
        if found is None:
            raise ResourceNotFoundError("Homework", homework_id)
        homework, workspace_model, tutor_student_id = found
        workspace = workspace_mapper.to_domain(workspace_model)
        return StudentHomework(
            homework=homework_mapper.to_domain(homework),
            tutor_id=workspace.tutor_id,
            tutor_student_id=tutor_student_id,
            workspace_active=workspace.is_active,
        )

    async def get_all(
        self, workspace_ids: list[WorkspaceId], status: HomeworkStatus | None, page: PageRequest
    ) -> PageResponse[Homework]:
        stmt = select(HomeworkModel).where(HomeworkModel.workspace_id.in_(workspace_ids))

        if status:
            stmt = stmt.where(HomeworkModel.status == status.value)

        total_elements = (
            await self.session.execute(select(func.count()).select_from(stmt.subquery()))
        ).scalar_one()

        stmt = stmt.order_by(HomeworkModel.due_date.asc().nulls_last())
        stmt = stmt.limit(page.limit).offset(page.offset)

        result = await self.session.execute(stmt)
        content = [homework_mapper.to_domain(row[0]) for row in result]

        return PageResponse.of(content, page, total_elements)

    async def save(self, homework: Homework) -> None:
        model = HomeworkModel(**homework_mapper.to_dict(homework))
        self.session.add(model)
        await self.session.flush()

    async def update(self, homework: Homework) -> None:
        model = HomeworkModel(**homework_mapper.to_dict(homework))
        await self.session.merge(model)
        await self.session.flush()

    async def delete(self, homework_id: HomeworkId) -> None:
        stmt = delete(HomeworkModel).where(HomeworkModel.id == homework_id)
        await self.session.execute(stmt)
        await self.session.flush()


class SqlAlchemyHomeworkAttachmentRepository(HomeworkAttachmentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, attachment: HomeworkAttachment) -> None:
        await self.session.execute(
            insert(HomeworkAttachmentModel).values(**attachment.model_dump())
        )

    async def get(
        self, homework_id: HomeworkId, attachment_id: HomeworkAttachmentId
    ) -> HomeworkAttachment | None:
        model = (
            await self.session.execute(
                select(HomeworkAttachmentModel).where(
                    HomeworkAttachmentModel.homework_id == homework_id,
                    HomeworkAttachmentModel.id == attachment_id,
                )
            )
        ).scalar_one_or_none()
        return HomeworkAttachment.model_validate(model) if model else None

    async def list_by_homework(self, homework_id: HomeworkId) -> list[HomeworkAttachment]:
        models = (
            await self.session.execute(
                select(HomeworkAttachmentModel)
                .where(HomeworkAttachmentModel.homework_id == homework_id)
                .order_by(HomeworkAttachmentModel.created_at, HomeworkAttachmentModel.id)
            )
        ).scalars()
        return [HomeworkAttachment.model_validate(model) for model in models]

    async def delete(self, attachment_id: HomeworkAttachmentId) -> None:
        await self.session.execute(
            delete(HomeworkAttachmentModel).where(HomeworkAttachmentModel.id == attachment_id)
        )


class SqlAlchemyHomeworkMaterialRepository(HomeworkMaterialRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, link: HomeworkMaterial) -> None:
        await self.session.execute(insert(HomeworkMaterialModel).values(**link.model_dump()))

    async def exists(self, homework_id: HomeworkId, material_id: MaterialId) -> bool:
        found = (
            await self.session.execute(
                select(HomeworkMaterialModel.material_id).where(
                    HomeworkMaterialModel.homework_id == homework_id,
                    HomeworkMaterialModel.material_id == material_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_homework(self, homework_id: HomeworkId) -> list[HomeworkMaterial]:
        models = (
            await self.session.execute(
                select(HomeworkMaterialModel)
                .where(HomeworkMaterialModel.homework_id == homework_id)
                .order_by(HomeworkMaterialModel.attached_at)
            )
        ).scalars()
        return [HomeworkMaterial.model_validate(model) for model in models]

    async def delete(self, homework_id: HomeworkId, material_id: MaterialId) -> None:
        await self.session.execute(
            delete(HomeworkMaterialModel).where(
                HomeworkMaterialModel.homework_id == homework_id,
                HomeworkMaterialModel.material_id == material_id,
            )
        )
