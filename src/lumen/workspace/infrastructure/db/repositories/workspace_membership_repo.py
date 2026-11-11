from sqlalchemy import delete, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.student.infrastructure.db.models import TutorStudentModel
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.interfaces.repositories import WorkspaceMembershipRepository
from lumen.workspace.infrastructure.db.mappers import membership_mapper
from lumen.workspace.infrastructure.db.models import WorkspaceMembershipModel


class SqlAlchemyWorkspaceMembershipRepository(WorkspaceMembershipRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, membership: WorkspaceMembership) -> None:
        await self.session.execute(
            insert(WorkspaceMembershipModel).values(**membership_mapper.to_dict(membership))
        )

    async def exists(self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId) -> bool:
        found = (
            await self.session.execute(
                select(WorkspaceMembershipModel.id).where(
                    WorkspaceMembershipModel.workspace_id == workspace_id,
                    WorkspaceMembershipModel.tutor_student_id == tutor_student_id,
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def find_for_student(
        self, workspace_id: WorkspaceId, student_id: UserId
    ) -> WorkspaceMembership | None:
        model = (
            await self.session.execute(
                select(WorkspaceMembershipModel)
                .join(
                    TutorStudentModel,
                    TutorStudentModel.id == WorkspaceMembershipModel.tutor_student_id,
                )
                .where(
                    WorkspaceMembershipModel.workspace_id == workspace_id,
                    TutorStudentModel.student_id == student_id,
                )
            )
        ).scalar_one_or_none()
        return membership_mapper.to_domain(model) if model else None

    async def list_by_workspace(self, workspace_id: WorkspaceId) -> list[WorkspaceMembership]:
        models = (
            (
                await self.session.execute(
                    select(WorkspaceMembershipModel)
                    .where(WorkspaceMembershipModel.workspace_id == workspace_id)
                    .order_by(WorkspaceMembershipModel.added_at.asc())
                )
            )
            .scalars()
            .all()
        )
        return [membership_mapper.to_domain(model) for model in models]

    async def delete(self, workspace_id: WorkspaceId, tutor_student_id: TutorStudentId) -> None:
        await self.session.execute(
            delete(WorkspaceMembershipModel).where(
                WorkspaceMembershipModel.workspace_id == workspace_id,
                WorkspaceMembershipModel.tutor_student_id == tutor_student_id,
            )
        )
