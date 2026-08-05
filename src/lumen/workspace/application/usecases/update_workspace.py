from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.application.dto.workspace import UpdateWorkspaceCommand
from lumen.workspace.application.usecases.ownership import load_owned_workspace
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class UpdateWorkspaceUseCase(UseCase):
    def __init__(self, workspace_repo: WorkspaceRepository) -> None:
        self.workspace_repo = workspace_repo

    async def execute(
        self, tutor_id: TutorId, workspace_id: WorkspaceId, command: UpdateWorkspaceCommand
    ) -> Workspace:
        workspace = await load_owned_workspace(self.workspace_repo, tutor_id, workspace_id)

        workspace.update(
            name=command.name if command.name is not None else workspace.name,
            description=command.description
            if command.description is not None
            else workspace.description,
            lesson_price=command.lesson_price
            if command.lesson_price is not None
            else workspace.lesson_price,
        )
        await self.workspace_repo.save(workspace)

        return workspace
