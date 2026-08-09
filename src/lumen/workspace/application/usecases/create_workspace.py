from lumen.core.db.uow import UnitOfWork
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId
from lumen.workspace.application.dto.workspace import CreateWorkspaceCommand
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class CreateWorkspaceUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def execute(self, tutor_id: TutorId, command: CreateWorkspaceCommand) -> Workspace:
        workspace = Workspace(
            tutor_id=tutor_id,
            name=command.name,
            description=command.description,
            lesson_price=command.lesson_price,
        )
        await self.workspace_repo.create(workspace)
        await self.uow.commit()

        return workspace
