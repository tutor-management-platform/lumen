from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.usecases.get_accessible_workspace_ids import (
    GetAccessibleWorkspaceIdsUseCase,
)
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


class GetHomeworksUseCase:
    def __init__(
        self,
        homework_repo: HomeworkRepository,
        get_accessible_workspace_ids: GetAccessibleWorkspaceIdsUseCase,
    ) -> None:
        self.homework_repo = homework_repo
        self.get_accessible_workspace_ids = get_accessible_workspace_ids

    async def __call__(
        self,
        claims: AccessClaims,
        workspace_id: WorkspaceId | None,
        status: HomeworkStatus | None,
        page: PageRequest,
    ) -> PageResponse[Homework]:
        workspace_ids = await self.get_accessible_workspace_ids(claims)
        if workspace_id is not None:
            if workspace_id not in workspace_ids:
                raise ResourceNotFoundError("Workspace", workspace_id)
            workspace_ids = [workspace_id]

        if not workspace_ids:
            return PageResponse.of([], page, 0)
        return await self.homework_repo.get_all(workspace_ids, status, page)
