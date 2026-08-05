from sqlalchemy import ColumnElement, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository
from lumen.workspace.infrastructure.db.mappers import workspace_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceModel

UPDATABLE = ("name", "description", "lesson_price", "currency", "status", "updated_at")


def _filters(tutor_id: TutorId, status: WorkspaceStatus | None) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [WorkspaceModel.tutor_id == tutor_id]
    if status is not None:
        filters.append(WorkspaceModel.status == status.value)
    return filters


class SqlAlchemyWorkspaceRepository(WorkspaceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, workspace: Workspace) -> None:
        statement = insert(WorkspaceModel).values(**workspace_mapper.to_columns(workspace))
        await self.session.execute(
            statement.on_conflict_do_update(
                index_elements=[WorkspaceModel.id],
                set_={column: statement.excluded[column] for column in UPDATABLE},
            )
        )

    async def get_by_id(self, workspace_id: WorkspaceId) -> Workspace | None:
        model = await self.session.get(WorkspaceModel, workspace_id)
        return workspace_mapper.to_domain(model) if model else None

    async def list_by_tutor(
        self, tutor_id: TutorId, status: WorkspaceStatus | None, limit: int, offset: int
    ) -> list[Workspace]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceModel)
                    .where(*_filters(tutor_id, status))
                    .order_by(WorkspaceModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [workspace_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: TutorId, status: WorkspaceStatus | None) -> int:
        return (
            await self.session.execute(
                select(func.count()).select_from(WorkspaceModel).where(*_filters(tutor_id, status))
            )
        ).scalar_one()
