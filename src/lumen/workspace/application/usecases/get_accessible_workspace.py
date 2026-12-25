from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.usecases.get_accessible_workspace_ids import (
    GetAccessibleWorkspaceIdsUseCase,
)
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class GetAccessibleWorkspaceUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(self, claims: AccessClaims, workspace_id: WorkspaceId) -> Workspace:
        workspace = (
            await self.workspace_repo.get_by_id(workspace_id)
            if workspace_id in await self.get_accessible_workspace_ids(claims)
            else None
        )
        if workspace is None:
            raise ResourceNotFoundError("Workspace", workspace_id)
        return workspace
