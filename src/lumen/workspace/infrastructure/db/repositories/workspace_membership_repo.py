from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import StudentId, WorkspaceId
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import WorkspaceMembershipRepository
from lumen.workspace.infrastructure.db.mappers import membership_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceMembershipModel


class SqlAlchemyWorkspaceMembershipRepository(WorkspaceMembershipRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def save(self, membership: WorkspaceMembership) -> None:
        statement = insert(WorkspaceMembershipModel).values(
            **membership_mapper.to_columns(membership)
        )
        await self.session.execute(
            statement.on_conflict_do_nothing(index_elements=[WorkspaceMembershipModel.id])
        )

    async def exists(self, workspace_id: WorkspaceId, student_id: StudentId) -> bool:
        found = (
            await self.session.execute(
                select(WorkspaceMembershipModel.id).where(
                    WorkspaceMembershipModel.workspace_id == workspace_id,
                    WorkspaceMembershipModel.student_id == student_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .where(WorkspaceMembershipModel.workspace_id == workspace_id)
                    .order_by(WorkspaceMembershipModel.joined_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [membership_mapper.to_domain(model) for model in models]

    async def delete(self, workspace_id: WorkspaceId, student_id: StudentId) -> None:
        await self.session.execute(
            delete(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.workspace_id == workspace_id,
                WorkspaceMembershipModel.student_id == student_id,
            )
        )
