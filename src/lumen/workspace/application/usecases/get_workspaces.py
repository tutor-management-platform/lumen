from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.workspace.application.usecases.get_accessible_workspace_ids import (
    GetAccessibleWorkspaceIdsUseCase,
)
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class GetWorkspacesUseCase:
    def __init__(
        self,
        workspace_repo: WorkspaceRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.workspace_repo = workspace_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(
        self, claims: AccessClaims, status: WorkspaceStatus | None, page_request: PageRequest
    ) -> PageResponse[Workspace]:
        ids = await self.get_accessible_workspace_ids(claims)
        if not ids:
            return PageResponse.of([], page_request, 0)
        total = await self.workspace_repo.count_by_ids(ids, status)
        workspaces = await self.workspace_repo.list_by_ids(
            ids, status, page_request.limit, page_request.offset
        )
        return PageResponse.of(workspaces, page_request, total)
