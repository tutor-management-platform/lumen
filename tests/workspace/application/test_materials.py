import pytest

from lumen.shared.errors import InvalidStateError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.application.materials import (
    AttachMaterialToWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialsUseCase,
)
from lumen.workspace.domain.workspace import WorkspaceMaterial, WorkspaceStatus

PAGE = PageRequest(page=0, size=20)


class TestAttachMaterialToWorkspace:
    @pytest.fixture
    def use_case(
        self, uow, workspace_repo, attachment_repo, get_material
    ) -> AttachMaterialToWorkspaceUseCase:
        return AttachMaterialToWorkspaceUseCase(uow, workspace_repo, attachment_repo, get_material)

    # GIVEN a class and a material of the tutor
    # WHEN the tutor attaches the material to the class
    # THEN the link is stored, and the material is returned with the time it was attached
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

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN a material is attached to it
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, attachment_repo, workspace, tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, material.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        attachment_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN an archived class
    # WHEN the tutor attaches a material to it
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_tutor.return_value = archived

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, archived.id, material.id)

        attachment_repo.create.assert_not_awaited()

    # GIVEN a material of another tutor
    # WHEN it is attached to a class
    # THEN the material is not found, and nothing is stored
    async def test_rejects_another_tutors_material(
        self, use_case, attachment_repo, get_material, workspace, tutor_id, material
    ):
        get_material.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.create.assert_not_awaited()

    # GIVEN a material that is already attached to the class
    # WHEN the tutor attaches it again
    # THEN the request is refused, and nothing is stored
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

    # GIVEN a class of the tutor
    # WHEN the tutor detaches a material from it
    # THEN the link to the material is deleted
    async def test_detaches_the_material(
        self, use_case, attachment_repo, workspace, tutor_id, material
    ):
        await use_case(tutor_id, workspace.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(workspace.id, material.id)

    # GIVEN an archived class
    # WHEN the tutor detaches a material from it
    # THEN the link to the material is deleted
    async def test_detaches_from_an_archived_workspace(
        self, use_case, workspace_repo, attachment_repo, make_workspace, tutor_id, material
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_tutor.return_value = archived

        await use_case(tutor_id, archived.id, material.id)

        attachment_repo.delete.assert_awaited_once_with(archived.id, material.id)

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN a material is detached from it
    # THEN the class is not found, and nothing is deleted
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

    # GIVEN a class with attached materials
    # WHEN the tutor opens a page of them
    # THEN the materials are returned with the time they were attached and the total number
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
        attachment_repo.list_by_workspace.return_value = Page(items=[attachment], total=11)
        get_materials_by_ids.return_value = [material]

        page = await use_case(tutor_id, workspace.id, PAGE)

        assert [entry.material.id for entry in page.items] == [material.id]
        assert [entry.attached_at for entry in page.items] == [attachment.attached_at]
        assert page.total == 11
        attachment_repo.list_by_workspace.assert_awaited_once_with(workspace.id, PAGE)
        get_materials_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    # GIVEN a class with a newer and an older material
    # WHEN the tutor opens a page of them
    # THEN the order stays the same as in the storage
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
        attachment_repo.list_by_workspace.return_value = Page(
            items=[
                WorkspaceMaterial(workspace_id=workspace.id, material_id=newer.id),
                WorkspaceMaterial(workspace_id=workspace.id, material_id=older.id),
            ],
            total=2,
        )
        get_materials_by_ids.return_value = [newer, older]

        page = await use_case(tutor_id, workspace.id, PAGE)

        assert [entry.material.title for entry in page.items] == ["Newer", "Older"]

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN its materials are opened
    # THEN the class is not found, and no material is read
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, attachment_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, PAGE)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        attachment_repo.list_by_workspace.assert_not_awaited()
