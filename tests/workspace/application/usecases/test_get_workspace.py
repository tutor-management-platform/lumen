import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.workspaces import GetWorkspaceUseCase


@pytest.fixture
def use_case(workspace_repo) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


class TestGetWorkspace:
    async def test_returns_the_workspace(self, use_case, workspace, tutor_id):
        assert await use_case(tutor_id, workspace.id) == workspace

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)
