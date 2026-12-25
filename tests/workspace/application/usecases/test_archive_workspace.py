import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.workspace.application.workspaces import ArchiveWorkspaceUseCase
from lumen.workspace.domain.workspace import WorkspaceStatus


@pytest.fixture
def use_case(uow, workspace_repo) -> ArchiveWorkspaceUseCase:
    return ArchiveWorkspaceUseCase(uow, workspace_repo)


class TestArchiveWorkspace:
    async def test_archives_an_active_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ARCHIVED
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_already_archived_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.archive()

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
