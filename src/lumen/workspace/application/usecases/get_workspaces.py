from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId
from lumen.workspace.domain.entities import Workspace
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


class GetWorkspacesUseCase(UseCase):
    def __init__(self, workspace_repo: WorkspaceRepository) -> None:
        self.workspace_repo = workspace_repo

    async def execute(
        self, tutor_id: TutorId, status: WorkspaceStatus | None, page_request: PageRequest
    ) -> PageResponse[Workspace]:
        total = await self.workspace_repo.count_by_tutor(tutor_id, status)
        workspaces = await self.workspace_repo.list_by_tutor(
            tutor_id, status, page_request.limit, page_request.offset
        )
        return PageResponse.of(workspaces, page_request, total)
