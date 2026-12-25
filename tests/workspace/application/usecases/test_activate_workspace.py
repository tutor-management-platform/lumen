import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.workspace.application.workspaces import ActivateWorkspaceUseCase
from lumen.workspace.domain.workspace import WorkspaceStatus


@pytest.fixture
def use_case(uow, workspace_repo) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(uow, workspace_repo)


@pytest.fixture
def workspace_repo(workspace_repo, workspace):
    workspace.archive()
    return workspace_repo


class TestActivateWorkspace:
    async def test_activates_an_archived_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ACTIVE
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_already_active_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.activate()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()
