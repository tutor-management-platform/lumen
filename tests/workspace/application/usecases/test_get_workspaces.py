from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.application.usecases import GetWorkspacesUseCase
from lumen.workspace.domain.enums import WorkspaceStatus


class TestGetWorkspaces:
    async def test_passes_tutor_status_and_window_to_the_repository_and_returns_its_page(
        self, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.list_by_tutor.return_value = [workspace]
        workspace_repo.count_by_tutor.return_value = 11

        result = await GetWorkspacesUseCase(workspace_repo)(
            tutor_id, WorkspaceStatus.ARCHIVED, PageRequest(page=2, size=5)
        )

        assert (result.content, result.total_elements, result.total_pages) == ([workspace], 11, 3)
        workspace_repo.count_by_tutor.assert_awaited_once_with(tutor_id, WorkspaceStatus.ARCHIVED)
        workspace_repo.list_by_tutor.assert_awaited_once_with(
            tutor_id, WorkspaceStatus.ARCHIVED, 5, 10
        )
