from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class ActivateWorkspaceUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def execute(self, tutor_id: TutorId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        if workspace.tutor_id != tutor_id:
            raise AccessDeniedError("Workspace does not belong to this tutor")

        workspace.activate()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()
