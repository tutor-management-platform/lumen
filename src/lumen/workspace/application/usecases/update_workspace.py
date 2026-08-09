from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.application.dto.workspace import UpdateWorkspaceCommand
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class UpdateWorkspaceUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def execute(
        self, tutor_id: TutorId, workspace_id: WorkspaceId, command: UpdateWorkspaceCommand
    ) -> Workspace:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        if workspace.tutor_id != tutor_id:
            raise AccessDeniedError("Workspace does not belong to this tutor")

        workspace.update(
            name=command.name if command.name is not None else workspace.name,
            description=command.description
            if command.description is not None
            else workspace.description,
            lesson_price=command.lesson_price
            if command.lesson_price is not None
            else workspace.lesson_price,
        )
        await self.workspace_repo.update(workspace)
        await self.uow.commit()

        return workspace
