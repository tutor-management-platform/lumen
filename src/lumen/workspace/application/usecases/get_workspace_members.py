from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.application.dto.workspace import WorkspaceMember
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class GetWorkspaceMembersUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        user_repo: UserRepository,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.user_repo = user_repo

    async def __call__(self, tutor_id: TutorId, workspace_id: WorkspaceId) -> list[WorkspaceMember]:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        if workspace.tutor_id != tutor_id:
            raise AccessDeniedError("Workspace does not belong to this tutor")

        memberships = await self.membership_repo.list_by_workspace(workspace_id)
        if not memberships:
            return []

        students = await self.user_repo.get_by_ids(
            [membership.student_id for membership in memberships]
        )
        by_id = {student.id: UserSummary.of(student) for student in students}

        return [
            WorkspaceMember(membership=membership, student=by_id[membership.student_id])
            for membership in memberships
            if membership.student_id in by_id
        ]
