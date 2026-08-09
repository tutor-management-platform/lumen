import pytest

from lumen.core.errors import AccessDeniedError, InvalidStateError, ResourceNotFoundError
from lumen.workspace.application.usecases import ActivateWorkspaceUseCase
from lumen.workspace.domain.enums import WorkspaceStatus


@pytest.fixture
def use_case(uow, workspace_repo) -> ActivateWorkspaceUseCase:
    return ActivateWorkspaceUseCase(uow, workspace_repo)


@pytest.fixture
def workspace_repo(workspace_repo, workspace):
    workspace.archive()
    return workspace_repo


class TestActivateWorkspace:
    async def test_activates_an_archived_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        await use_case.execute(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ACTIVE
        workspace_repo.update.assert_awaited_once_with(workspace)

    async def test_rejects_an_already_active_workspace(self, use_case, workspace, tutor_id):
        workspace.activate()

        with pytest.raises(InvalidStateError):
            await use_case.execute(tutor_id, workspace.id)

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, workspace_repo, workspace, other_tutor_id
    ):
        with pytest.raises(AccessDeniedError):
            await use_case.execute(other_tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()
