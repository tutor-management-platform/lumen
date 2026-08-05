import pytest

from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.workspace.application.usecases import GetWorkspaceUseCase


@pytest.fixture
def use_case(workspace_repo) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)


class TestGetWorkspace:
    async def test_returns_the_workspace(self, use_case, workspace, tutor_id):
        assert await use_case.execute(tutor_id, workspace.id) == workspace

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id)

    async def test_rejects_another_tutors_workspace(self, use_case, workspace, other_tutor_id):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, workspace.id)
