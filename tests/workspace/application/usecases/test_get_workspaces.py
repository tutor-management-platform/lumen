from unittest.mock import AsyncMock

import pytest

from lumen.core.schemas.pagination import PageRequest
from lumen.workspace.application.workspaces import GetWorkspacesUseCase
from lumen.workspace.domain.workspace import WorkspaceStatus


@pytest.fixture
def get_accessible_workspace_ids(workspace) -> AsyncMock:
    return AsyncMock(return_value=[workspace.id])


@pytest.fixture
def use_case(workspace_repo, get_accessible_workspace_ids) -> GetWorkspacesUseCase:
    return GetWorkspacesUseCase(workspace_repo, get_accessible_workspace_ids)


@pytest.fixture
def page() -> PageRequest:
    return PageRequest(page=0, size=20)


class TestGetWorkspaces:
    async def test_pages_through_the_accessible_workspaces(
        self, use_case, workspace_repo, workspace, tutor_claims, page
    ):
        workspace_repo.list_by_ids.return_value = [workspace]
        workspace_repo.count_by_ids.return_value = 1

        result = await use_case(tutor_claims, None, page)

        assert result.content == [workspace]
        assert result.total_elements == 1
        workspace_repo.list_by_ids.assert_awaited_once_with([workspace.id], None, 20, 0)

    async def test_reports_the_page_geometry(self, use_case, workspace_repo, tutor_claims, page):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 42

        result = await use_case(tutor_claims, None, page)

        assert result.total_elements == 42
        assert result.total_pages == 3

    async def test_passes_the_status_filter(
        self, use_case, workspace_repo, workspace, tutor_claims, page
    ):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 0

        await use_case(tutor_claims, WorkspaceStatus.ARCHIVED, page)

        workspace_repo.count_by_ids.assert_awaited_once_with(
            [workspace.id], WorkspaceStatus.ARCHIVED
        )
        workspace_repo.list_by_ids.assert_awaited_once_with(
            [workspace.id], WorkspaceStatus.ARCHIVED, 20, 0
        )

    async def test_passes_the_page_window(self, use_case, workspace_repo, workspace, tutor_claims):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 0

        await use_case(tutor_claims, None, PageRequest(page=2, size=5))

        workspace_repo.list_by_ids.assert_awaited_once_with([workspace.id], None, 5, 10)

    async def test_answers_an_empty_page_without_reading_workspaces(
        self, use_case, workspace_repo, get_accessible_workspace_ids, tutor_claims, page
    ):
        get_accessible_workspace_ids.return_value = []

        result = await use_case(tutor_claims, None, page)

        assert result.content == []
        assert result.total_elements == 0
        workspace_repo.count_by_ids.assert_not_awaited()
        workspace_repo.list_by_ids.assert_not_awaited()
