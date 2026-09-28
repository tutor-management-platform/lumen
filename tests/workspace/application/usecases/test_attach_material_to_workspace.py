import pytest

from lumen.core.errors import (
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.workspace.application.usecases import AttachMaterialToWorkspaceUseCase
from lumen.workspace.domain.enums import WorkspaceStatus


@pytest.fixture
def use_case(
    uow, workspace_repo, attachment_repo, get_material
) -> AttachMaterialToWorkspaceUseCase:
    return AttachMaterialToWorkspaceUseCase(uow, workspace_repo, attachment_repo, get_material)


class TestAttachMaterialToWorkspace:
    async def test_attaches_the_material(
        self, use_case, attachment_repo, uow, workspace, tutor_id, material
    ):
        entry = await use_case(tutor_id, workspace.id, material.id)

        assert entry.material.id == material.id
        assert entry.material.title == material.title
        stored = attachment_repo.create.await_args.args[0]
        assert stored.workspace_id == workspace.id
        assert stored.material_id == material.id
        assert entry.attached_at == stored.attached_at
        uow.commit.assert_awaited_once()

    async def test_rejects_an_unknown_workspace(
        self, use_case, workspace_repo, attachment_repo, workspace, tutor_id, material
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.create.assert_not_awaited()

    async def test_rejects_another_tutors_workspace(
        self, use_case, attachment_repo, workspace, other_tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, material.id)

        attachment_repo.create.assert_not_awaited()

    async def test_rejects_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_by_id.return_value = archived

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, archived.id, material.id)

        attachment_repo.create.assert_not_awaited()

    async def test_rejects_another_tutors_material(
        self, use_case, attachment_repo, get_material, workspace, tutor_id, material
    ):
        get_material.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.create.assert_not_awaited()

    async def test_rejects_a_material_that_is_already_attached(
        self, use_case, attachment_repo, workspace, tutor_id, material
    ):
        attachment_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.create.assert_not_awaited()
