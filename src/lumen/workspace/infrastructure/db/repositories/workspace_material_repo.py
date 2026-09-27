from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import MaterialId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMaterial
from lumen.workspace.domain.interfaces.repositories import WorkspaceMaterialRepository
from lumen.workspace.infrastructure.db.mappers import workspace_material_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceMaterialModel


class SqlAlchemyWorkspaceMaterialRepository(WorkspaceMaterialRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, attachment: WorkspaceMaterial) -> None:
        await self.session.execute(
            insert(WorkspaceMaterialModel).values(**workspace_material_mapper.to_dict(attachment))
        )

    async def exists(self, workspace_id: WorkspaceId, material_id: MaterialId) -> bool:
        found = (
            await self.session.execute(
                select(WorkspaceMaterialModel.material_id).where(
                    WorkspaceMaterialModel.workspace_id == workspace_id,
                    WorkspaceMaterialModel.material_id == material_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_workspace(
        self, workspace_id: WorkspaceId, limit: int, offset: int
    ) -> list[WorkspaceMaterial]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMaterialModel)
                    .where(WorkspaceMaterialModel.workspace_id == workspace_id)
                    .order_by(WorkspaceMaterialModel.attached_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_material_mapper.to_domain(model) for model in models]

    async def count_by_workspace(self, workspace_id: WorkspaceId) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(WorkspaceMaterialModel)
                .where(WorkspaceMaterialModel.workspace_id == workspace_id)
            )
        ).scalar_one()

    async def delete(self, workspace_id: WorkspaceId, material_id: MaterialId) -> None:
        await self.session.execute(
            delete(WorkspaceMaterialModel).where(
                WorkspaceMaterialModel.workspace_id == workspace_id,
                WorkspaceMaterialModel.material_id == material_id,
            )
        )
