import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.workspace.application.materials import DetachMaterialFromWorkspaceUseCase
from lumen.workspace.domain.workspace import WorkspaceStatus


@pytest.fixture
def use_case(uow, workspace_repo, attachment_repo) -> DetachMaterialFromWorkspaceUseCase:
    return DetachMaterialFromWorkspaceUseCase(uow, workspace_repo, attachment_repo)


class TestDetachMaterialFromWorkspace:
    async def test_detaches_the_material(
        self, use_case, attachment_repo, workspace, tutor_id, material
    ):
        await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(workspace.id, material.id)

    async def test_detaches_from_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_by_id.return_value = archived

        await use_case(tutor_id, archived.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(archived.id, material.id)

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, attachment_repo, workspace, other_tutor_id, material, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, material.id)

        attachment_repo.delete.assert_not_awaited()
