from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class ActivateWorkspaceUseCase:
    def __init__(self, uow: UnitOfWork, workspace_repo: WorkspaceRepository) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo

    async def __call__(self, tutor_id: UserId, workspace_id: WorkspaceId) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        workspace.activate()
        await self.workspace_repo.update(workspace)
        await self.uow.commit()
