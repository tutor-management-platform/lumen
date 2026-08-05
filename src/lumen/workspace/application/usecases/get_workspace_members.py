from lumen.core.usecase import UseCase
from lumen.identity.application.services import IdentityQueryService
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.application.dto.workspace import WorkspaceMember
from lumen.workspace.application.usecases.ownership import load_owned_workspace
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class GetWorkspaceMembersUseCase(UseCase):
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
        identity_query_service: IdentityQueryService,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo
        self.identity_query_service = identity_query_service

    async def execute(self, tutor_id: TutorId, workspace_id: WorkspaceId) -> list[WorkspaceMember]:
        await load_owned_workspace(self.workspace_repo, tutor_id, workspace_id)

        memberships = await self.membership_repo.list_by_workspace(workspace_id)
        if not memberships:
            return []

        students = await self.identity_query_service.get_by_ids(
            [membership.student_id for membership in memberships]
        )
        by_id = {student.id: student for student in students}

        return [
            WorkspaceMember(membership=membership, student=by_id[membership.student_id])
            for membership in memberships
            if membership.student_id in by_id
        ]
