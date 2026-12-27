from uuid import uuid4

import pytest

from lumen.shared.errors import InvalidStateError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.workspace.application.materials import (
    AttachMaterialToWorkspaceUseCase,
    DetachMaterialFromWorkspaceUseCase,
    GetWorkspaceMaterialDownloadUrlUseCase,
    GetWorkspaceMaterialsUseCase,
)
from lumen.workspace.application.workspaces import GetAccessibleWorkspaceUseCase
from lumen.workspace.domain.workspace import WorkspaceMaterial, WorkspaceStatus

PAGE = PageRequest(page=0, size=20)


@pytest.fixture
def get_accessible_workspace(
    workspace_repo, get_tutor_student_ids
) -> GetAccessibleWorkspaceUseCase:
    return GetAccessibleWorkspaceUseCase(workspace_repo, get_tutor_student_ids)


@pytest.fixture
def archived_for_members(workspace_repo, make_workspace):
    archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
    workspace_repo.get_for_tutor.return_value = archived
    workspace_repo.get_for_student.return_value = archived
    return archived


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
        self, attachment_repo, get_accessible_workspace, get_materials_by_ids
    ) -> GetWorkspaceMaterialsUseCase:
        return GetWorkspaceMaterialsUseCase(
            attachment_repo, get_accessible_workspace, get_materials_by_ids
        )

    @pytest.fixture
    def attached(self, attachment_repo, get_materials_by_ids, workspace, make_material):
        material = make_material(category_id=uuid4())
        attachment = WorkspaceMaterial(workspace_id=workspace.id, material_id=material.id)
        attachment_repo.list_by_workspace.return_value = Page(items=[attachment], total=11)
        get_materials_by_ids.return_value = [material]
        return material, attachment

    # GIVEN a class with an attached material in a category
    # WHEN the tutor opens a page of them
    # THEN the material is returned with its category, the time it was attached and the total
    async def test_returns_a_page_of_attached_materials(
        self, use_case, attachment_repo, get_materials_by_ids, attached, workspace, tutor_claims
    ):
        material, attachment = attached

        page = await use_case(tutor_claims, workspace.id, PAGE)

        assert [entry.material.id for entry in page.items] == [material.id]
        assert [entry.material.category_id for entry in page.items] == [material.category_id]
        assert [entry.attached_at for entry in page.items] == [attachment.attached_at]
        assert page.total == 11
        attachment_repo.list_by_workspace.assert_awaited_once_with(workspace.id, PAGE)
        get_materials_by_ids.assert_awaited_once_with(workspace.tutor_id, [material.id])

    # GIVEN a student in a class with an attached material in a category
    # WHEN the student opens a page of them
    # THEN the material of the tutor is returned without its category
    async def test_shows_a_member_the_materials_without_a_category(
        self, use_case, get_materials_by_ids, attached, workspace, student_claims
    ):
        material, _ = attached

        page = await use_case(student_claims, workspace.id, PAGE)

        assert [entry.material.id for entry in page.items] == [material.id]
        assert [entry.material.category_id for entry in page.items] == [None]
        assert page.total == 11
        get_materials_by_ids.assert_awaited_once_with(workspace.tutor_id, [material.id])

    # GIVEN a class with a newer and an older material
    # WHEN the tutor opens a page of them
    # THEN the order stays the same as in the storage
    async def test_keeps_the_order_the_material_lookup_returns(
        self,
        use_case,
        attachment_repo,
        get_materials_by_ids,
        workspace,
        tutor_claims,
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

        page = await use_case(tutor_claims, workspace.id, PAGE)

        assert [entry.material.title for entry in page.items] == ["Newer", "Older"]

    # GIVEN a class that is missing, foreign or that the student is not or no longer in
    # WHEN the tutor or the student opens its materials
    # THEN the class is not found, and no material is read
    @pytest.mark.usefixtures("foreign_workspace")
    @pytest.mark.parametrize("claims", ["tutor_claims", "student_claims"])
    async def test_hides_a_workspace_out_of_reach(
        self, use_case, attachment_repo, workspace, claims, request
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(request.getfixturevalue(claims), workspace.id, PAGE)

        attachment_repo.list_by_workspace.assert_not_awaited()

    # GIVEN an archived class
    # WHEN a member opens its materials
    # THEN the class is not found, and no material is read
    async def test_hides_an_archived_workspace_from_a_member(
        self, use_case, attachment_repo, archived_for_members, student_claims
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(student_claims, archived_for_members.id, PAGE)

        attachment_repo.list_by_workspace.assert_not_awaited()

    # GIVEN an archived class
    # WHEN its tutor opens its materials
    # THEN the page is returned
    async def test_keeps_an_archived_workspace_for_its_tutor(
        self, use_case, attachment_repo, archived_for_members, tutor_claims
    ):
        await use_case(tutor_claims, archived_for_members.id, PAGE)

        attachment_repo.list_by_workspace.assert_awaited_once_with(archived_for_members.id, PAGE)


class TestGetWorkspaceMaterialDownloadUrl:
    @pytest.fixture
    def use_case(
        self, attachment_repo, storage, get_accessible_workspace, get_materials_by_ids
    ) -> GetWorkspaceMaterialDownloadUrlUseCase:
        return GetWorkspaceMaterialDownloadUrlUseCase(
            attachment_repo, storage, get_accessible_workspace, get_materials_by_ids
        )

    @pytest.fixture
    def attached(self, attachment_repo, get_materials_by_ids, material) -> None:
        attachment_repo.exists.return_value = True
        get_materials_by_ids.return_value = [material]

    # GIVEN a material attached to a class
    # WHEN the tutor or a member asks for its download link
    # THEN the key of the material of the tutor is signed under the file name
    @pytest.mark.usefixtures("attached")
    @pytest.mark.parametrize("claims", ["tutor_claims", "student_claims"])
    async def test_signs_an_attached_material(
        self,
        use_case,
        attachment_repo,
        storage,
        get_materials_by_ids,
        workspace,
        material,
        claims,
        request,
    ):
        url = await use_case(request.getfixturevalue(claims), workspace.id, material.id)

        assert url == "https://storage.test/download"
        attachment_repo.exists.assert_awaited_once_with(workspace.id, material.id)
        get_materials_by_ids.assert_awaited_once_with(workspace.tutor_id, [material.id])
        storage.generate_presigned_download_url.assert_awaited_once_with(
            material.s3_object_key, material.file_name
        )

    # GIVEN a material that is not or no longer attached to the class
    # WHEN a member asks for its download link
    # THEN the material is not found, and nothing is signed
    async def test_hides_a_material_not_attached_to_the_workspace(
        self, use_case, storage, get_materials_by_ids, workspace, material, student_claims
    ):
        with pytest.raises(ResourceNotFoundError, match="WorkspaceMaterial"):
            await use_case(student_claims, workspace.id, material.id)

        get_materials_by_ids.assert_not_awaited()
        storage.generate_presigned_download_url.assert_not_awaited()

    # GIVEN an attached material that is gone from the library of the tutor
    # WHEN a member asks for its download link
    # THEN the material is not found, and nothing is signed
    async def test_hides_a_material_missing_from_the_library(
        self, use_case, attachment_repo, storage, workspace, material, student_claims
    ):
        attachment_repo.exists.return_value = True

        with pytest.raises(ResourceNotFoundError, match="WorkspaceMaterial"):
            await use_case(student_claims, workspace.id, material.id)

        storage.generate_presigned_download_url.assert_not_awaited()

    # GIVEN a class that is missing, foreign or that the student is not or no longer in
    # WHEN the tutor or the student asks for the download link of a material in it
    # THEN the class is not found, and nothing is signed
    @pytest.mark.usefixtures("foreign_workspace", "attached")
    @pytest.mark.parametrize("claims", ["tutor_claims", "student_claims"])
    async def test_hides_a_workspace_out_of_reach(
        self, use_case, attachment_repo, storage, workspace, material, claims, request
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(request.getfixturevalue(claims), workspace.id, material.id)

        attachment_repo.exists.assert_not_awaited()
        storage.generate_presigned_download_url.assert_not_awaited()

    # GIVEN a material attached to an archived class
    # WHEN a member asks for its download link
    # THEN the class is not found, and nothing is signed
    @pytest.mark.usefixtures("attached")
    async def test_hides_an_archived_workspace_from_a_member(
        self, use_case, storage, archived_for_members, material, student_claims
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(student_claims, archived_for_members.id, material.id)

        storage.generate_presigned_download_url.assert_not_awaited()

    # GIVEN a material attached to an archived class
    # WHEN its tutor asks for its download link
    # THEN the link is signed
    @pytest.mark.usefixtures("attached")
    async def test_keeps_an_archived_workspace_for_its_tutor(
        self, use_case, archived_for_members, material, tutor_claims
    ):
        assert (
            await use_case(tutor_claims, archived_for_members.id, material.id)
            == "https://storage.test/download"
        )
