from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.application.usecases.ownership import load_owned_workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class ActivateWorkspaceUseCase(UseCase):
    def __init__(self, workspace_repo: WorkspaceRepository) -> None:
        self.workspace_repo = workspace_repo

    async def execute(self, tutor_id: TutorId, workspace_id: WorkspaceId) -> None:
        workspace = await load_owned_workspace(self.workspace_repo, tutor_id, workspace_id)

        workspace.activate()
        await self.workspace_repo.save(workspace)
