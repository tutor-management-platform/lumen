from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import StudentId, TutorId, WorkspaceId
from lumen.workspace.application.usecases.ownership import load_owned_workspace
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)


class RemoveStudentFromWorkspaceUseCase(UseCase):
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        membership_repo: WorkspaceMembershipRepository,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.membership_repo = membership_repo

    async def execute(
        self, tutor_id: TutorId, workspace_id: WorkspaceId, student_id: StudentId
    ) -> None:
        await load_owned_workspace(self.workspace_repo, tutor_id, workspace_id)

        await self.membership_repo.delete(workspace_id, student_id)
