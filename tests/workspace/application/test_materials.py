import pytest

from lumen.core.errors import InvalidStateError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.shared.pagination import PageRequest
from lumen.workspace.application.materials import (
    AttachMaterialToWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialsUseCase,
)
from lumen.workspace.domain.workspace import WorkspaceMaterial, WorkspaceStatus


class TestAttachMaterialToWorkspace:
    @pytest.fixture
    def use_case(
        self, uow, workspace_repo, attachment_repo, get_material
    ) -> AttachMaterialToWorkspaceUseCase:
        return AttachMaterialToWorkspaceUseCase(uow, workspace_repo, attachment_repo, get_material)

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

    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, attachment_repo, workspace, tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, material.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        attachment_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_rejects_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_tutor.return_value = archived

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


class TestDetachMaterialFromWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo, attachment_repo) -> DetachMaterialFromWorkspaceUseCase:
        return DetachMaterialFromWorkspaceUseCase(uow, workspace_repo, attachment_repo)

    async def test_detaches_the_material(
        self, use_case, attachment_repo, workspace, tutor_id, material
    ):
        await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(workspace.id, material.id)

    async def test_detaches_from_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_tutor.return_value = archived

        await use_case(tutor_id, archived.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(archived.id, material.id)

    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, attachment_repo, workspace, tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, material.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        attachment_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetWorkspaceMaterials:
    @pytest.fixture
    def use_case(
        self, workspace_repo, attachment_repo, get_materials_by_ids
    ) -> GetWorkspaceMaterialsUseCase:
        return GetWorkspaceMaterialsUseCase(workspace_repo, attachment_repo, get_materials_by_ids)

    async def test_returns_a_page_of_attached_materials(
        self,
        use_case,
        attachment_repo,
        get_materials_by_ids,
        workspace,
        tutor_id,
        material,
    ):
        attachment = WorkspaceMaterial(workspace_id=workspace.id, material_id=material.id)
        attachment_repo.list_by_workspace.return_value = [attachment]
        attachment_repo.count_by_workspace.return_value = 1
        get_materials_by_ids.return_value = [material]

        page = await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        assert [entry.material.id for entry in page.content] == [material.id]
        assert [entry.attached_at for entry in page.content] == [attachment.attached_at]
        assert page.total_elements == 1
        attachment_repo.list_by_workspace.assert_awaited_once_with(workspace.id, 20, 0)
        get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    async def test_keeps_the_order_the_material_lookup_returns(
        self,
        use_case,
        attachment_repo,
        get_materials_by_ids,
        workspace,
        tutor_id,
        make_material,
    ):
        older = make_material(title="Older")
        newer = make_material(title="Newer")
        attachment_repo.list_by_workspace.return_value = [
            WorkspaceMaterial(workspace_id=workspace.id, material_id=newer.id),
            WorkspaceMaterial(workspace_id=workspace.id, material_id=older.id),
        ]
        attachment_repo.count_by_workspace.return_value = 2
        get_materials_by_ids.return_value = [newer, older]

        page = await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        assert [entry.material.title for entry in page.content] == ["Newer", "Older"]

    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, attachment_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, PageRequest(page=0, size=20))

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        attachment_repo.list_by_workspace.assert_not_awaited()
