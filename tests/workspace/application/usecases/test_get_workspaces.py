import pytest

from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.application.usecases import GetWorkspacesUseCase
from lumen.workspace.domain.enums import WorkspaceStatus


@pytest.fixture
def use_case(workspace_repo) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo)


@pytest.fixture
def page() -> PageRequest:
    return PageRequest(page=0, size=20)


class TestGetWorkspaces:
    async def test_returns_the_stored_workspaces(
        self, use_case, workspace_repo, workspace, tutor_id, page
    ):
        workspace_repo.list_by_tutor.return_value = [workspace]
        workspace_repo.count_by_tutor.return_value = 1

        result = await use_case.execute(tutor_id, None, page)

        assert result.content == [workspace]
        assert result.total_elements == 1

    async def test_reports_the_page_geometry(self, use_case, workspace_repo, tutor_id, page):
        workspace_repo.list_by_tutor.return_value = []
        workspace_repo.count_by_tutor.return_value = 42

        result = await use_case.execute(tutor_id, None, page)

        assert result.page == 0
        assert result.size == 20
        assert result.total_pages == 3

    async def test_passes_the_status_filter_down(self, use_case, workspace_repo, tutor_id, page):
        workspace_repo.list_by_tutor.return_value = []
        workspace_repo.count_by_tutor.return_value = 0

        await use_case.execute(tutor_id, WorkspaceStatus.ARCHIVED, page)

        workspace_repo.count_by_tutor.assert_awaited_once_with(tutor_id, WorkspaceStatus.ARCHIVED)
        workspace_repo.list_by_tutor.assert_awaited_once_with(
            tutor_id, WorkspaceStatus.ARCHIVED, 20, 0
        )

    async def test_translates_the_page_into_a_window(self, use_case, workspace_repo, tutor_id):
        workspace_repo.list_by_tutor.return_value = []
        workspace_repo.count_by_tutor.return_value = 0

        await use_case.execute(tutor_id, None, PageRequest(page=2, size=5))

        workspace_repo.list_by_tutor.assert_awaited_once_with(tutor_id, None, 5, 10)
