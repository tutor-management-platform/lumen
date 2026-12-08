from sqlalchemy import ColumnElement, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository
from lumen.workspace.infrastructure.db.mappers import workspace_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceMembershipModel, WorkspaceModel


def _filters(ids: list[WorkspaceId], status: WorkspaceStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [WorkspaceModel.id.in_(ids)]
    if status is not None:
        filters.append(WorkspaceModel.status == status.value)
    return filters


class SqlAlchemyWorkspaceRepository(WorkspaceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, workspace: Workspace) -> None:
        await self.session.execute(
            insert(WorkspaceModel).values(**workspace_mapper.to_dict(workspace))
        )

    async def update(self, workspace: Workspace) -> None:
        values = workspace_mapper.to_dict(workspace)
        await self.session.execute(
            update(WorkspaceModel).where(WorkspaceModel.id == values.pop("id")).values(**values)
        )

    async def get_by_id(self, workspace_id: WorkspaceId) -> Workspace | None:
        model = await self.session.get(WorkspaceModel, workspace_id)
        return workspace_mapper.to_domain(model) if model else None

    async def list_by_ids(
        self, ids: list[WorkspaceId], status: WorkspaceStatus | None, limit: int, offset: int
    ) -> list[Workspace]:
        if not ids:
            return []
        models = (
            (
                await self.session.execute(
                    select(WorkspaceModel)
                    .where(*_filters(ids, status))
                    .order_by(WorkspaceModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_mapper.to_domain(model) for model in models]

    async def count_by_ids(self, ids: list[WorkspaceId], status: WorkspaceStatus | None) -> int:
        if not ids:
            return 0
        return (
            await self.session.execute(
                select(func.count()).select_from(WorkspaceModel).where(*_filters(ids, status))
            )
        ).scalar_one()

    async def get_workspace_ids_by_tutor(self, tutor_id: UserId) -> list[WorkspaceId]:
        ids = (
            (
                await self.session.execute(
                    select(WorkspaceModel.id).where(WorkspaceModel.tutor_id == tutor_id)
                )
            )
            .scalars()
            .all()
        )
        return [WorkspaceId(id) for id in ids]

    async def get_workspace_ids_by_members(
        self, tutor_student_ids: list[TutorStudentId]
    ) -> list[WorkspaceId]:
        if not tutor_student_ids:
            return []
        ids = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel.workspace_id)
                    .where(
                        WorkspaceMembershipModel.tutor_student_id.in_(tutor_student_ids),
                        WorkspaceMembershipModel.removed_at.is_(None),
                    )
                    .distinct()
                )
            )
            .scalars()
            .all()
        )
        return [WorkspaceId(id) for id in ids]
