from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.workspace.domain.entities import HomeworkAttachment, HomeworkMaterial
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)
from lumen.workspace.infrastructure.db.models import HomeworkAttachmentModel, HomeworkMaterialModel


class SqlAlchemyHomeworkAttachmentRepository(HomeworkAttachmentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, attachment: HomeworkAttachment) -> None:
        await self.session.execute(
            insert(HomeworkAttachmentModel).values(**attachment.model_dump(mode="python"))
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
