from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import MaterialId, UserId, WorkspaceId
from lumen.workspace.domain.interfaces.repositories import (
    WorkspaceMaterialRepository,
    WorkspaceRepository,
)


class DetachMaterialFromWorkspaceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        workspace_repo: WorkspaceRepository,
        attachment_repo: WorkspaceMaterialRepository,
    ) -> None:
        self.uow = uow
        self.workspace_repo = workspace_repo
        self.attachment_repo = attachment_repo

    async def __call__(
        self, tutor_id: UserId, workspace_id: WorkspaceId, material_id: MaterialId
    ) -> None:
        workspace = await self.workspace_repo.get_by_id(workspace_id)
        if workspace is None or workspace.tutor_id != tutor_id:
            raise ResourceNotFoundError("Workspace", workspace_id)

        await self.attachment_repo.delete(workspace_id, material_id)
        await self.uow.commit()
