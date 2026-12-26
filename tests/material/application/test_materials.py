from uuid import uuid4

import pytest

from lumen.material.application.materials import (
    CreateMaterialCommand,
    CreateMaterialUseCase,
    DeleteMaterialUseCase,
    GetMaterialDownloadUrlUseCase,
    GetMaterialsByIdsUseCase,
    GetMaterialsUseCase,
    GetMaterialUseCase,
    UpdateMaterialCommand,
    UpdateMaterialUseCase,
)
from lumen.shared.domain.ids import MaterialCategoryId
from lumen.shared.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.shared.pagination import Page, PageRequest


@pytest.fixture
def command() -> CreateMaterialCommand:
    return CreateMaterialCommand(
        title="Present perfect",
        file_name="present-perfect.pdf",
        mime_type="application/pdf",
        file_size_bytes=24_576,
    )


class TestCreateMaterial:
    @pytest.fixture
    def use_case(
        self, uow, material_repo, category_repo, material_storage
    ) -> CreateMaterialUseCase:
        return CreateMaterialUseCase(uow, material_repo, category_repo, material_storage)

    # GIVEN the description of a file that the tutor wants to upload
    # WHEN the tutor creates a material
    # THEN it is stored under the key of the reserved upload, and the upload link is returned
    async def test_stores_the_material_under_the_reserved_upload_key(
        self, use_case, material_repo, material_storage, uow, tutor_id, command
    ):
        created = await use_case(tutor_id, command)

        upload = material_storage.generate_presigned_upload_url.return_value
        material = created.material
        assert created.upload == upload
        assert (
            material.tutor_id,
            material.title,
            material.file_name,
            material.mime_type,
            material.file_size_bytes,
            material.s3_object_key,
        ) == (
            tutor_id,
            "Present perfect",
            "present-perfect.pdf",
            "application/pdf",
            24_576,
            upload.key,
        )
        material_storage.generate_presigned_upload_url.assert_awaited_once_with(
            f"materials/{tutor_id}", "present-perfect.pdf", "application/pdf", 24_576
        )
        material_repo.create.assert_awaited_once_with(material)
        uow.commit.assert_awaited_once()

    # GIVEN a category of the tutor
    # WHEN the tutor creates a material in it
    # THEN the material belongs to this category
    async def test_attaches_the_material_to_the_category(
        self, use_case, category_repo, tutor_id, category, command
    ):
        created = await use_case(tutor_id, command.model_copy(update={"category_id": category.id}))

        assert created.material.category_id == category.id
        category_repo.exists.assert_awaited_once_with(tutor_id, category.id)

    # GIVEN a category that the tutor does not have
    # WHEN the tutor creates a material in it
    # THEN the category is reported as not found, no upload is reserved and nothing is stored
    async def test_rejects_an_unknown_category(
        self, use_case, category_repo, material_repo, material_storage, tutor_id, command
    ):
        category_repo.exists.return_value = False

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id, command.model_copy(update={"category_id": MaterialCategoryId(uuid4())})
            )

        material_storage.generate_presigned_upload_url.assert_not_awaited()
        material_repo.create.assert_not_awaited()


class TestGetMaterial:
    @pytest.fixture
    def use_case(self, material_repo) -> GetMaterialUseCase:
        return GetMaterialUseCase(material_repo)

    # GIVEN a material of the tutor
    # WHEN the tutor asks for it by id
    # THEN it is read from the repository for this tutor
    async def test_asks_the_repository_for_the_tutors_material(
        self, use_case, material_repo, tutor_id, material
    ):
        assert await use_case(tutor_id, material.id) == material
        material_repo.get_for_tutor.assert_awaited_once_with(tutor_id, material.id)


class TestGetMaterials:
    @pytest.fixture
    def use_case(self, material_repo) -> GetMaterialsUseCase:
        return GetMaterialsUseCase(material_repo)

    # GIVEN a tutor with 21 materials
    # WHEN the tutor asks for a page, with a category and without one
    # THEN the page of the repository is returned for exactly this category and page
    @pytest.mark.parametrize("category_id", [None, MaterialCategoryId(uuid4())])
    async def test_asks_the_repository_for_a_page_of_the_tutors_materials(
        self, use_case, material_repo, tutor_id, material, category_id
    ):
        material_repo.list_for_tutor.return_value = Page(items=[material], total=21)
        page_request = PageRequest(page=2, size=10)

        page = await use_case(tutor_id, category_id, page_request)

        assert page == Page(items=[material], total=21)
        material_repo.list_for_tutor.assert_awaited_once_with(tutor_id, category_id, page_request)


class TestGetMaterialsByIds:
    @pytest.fixture
    def use_case(self, material_repo) -> GetMaterialsByIdsUseCase:
        return GetMaterialsByIdsUseCase(material_repo)

    # GIVEN a material of the tutor
    # WHEN materials are asked for by their ids
    # THEN they are read from the repository for this tutor
    async def test_asks_the_repository_for_the_tutors_materials(
        self, use_case, material_repo, tutor_id, material
    ):
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id]) == [material]
        material_repo.get_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    # GIVEN two materials that the repository returns in the order of creation
    # WHEN they are asked for by ids in the opposite order
    # THEN the result follows the order of the ids
    async def test_keeps_the_order_of_the_requested_ids(
        self, use_case, material_repo, tutor_id, make_material
    ):
        first = make_material(title="First")
        second = make_material(title="Second")
        material_repo.get_by_ids.return_value = [first, second]

        listed = await use_case(tutor_id, [second.id, first.id])

        assert listed == [second, first]

    # GIVEN two ids, one of which the repository does not return
    # WHEN materials are asked for by these ids
    # THEN only the material that was found is returned
    async def test_drops_ids_the_repository_did_not_return(
        self, use_case, material_repo, tutor_id, material, make_material
    ):
        missing = make_material(title="Someone else's")
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id, missing.id]) == [material]

    # GIVEN an empty list of ids
    # WHEN materials are asked for by it
    # THEN the result is empty
    async def test_returns_nothing_without_ids(self, use_case, material_repo, tutor_id):
        material_repo.get_by_ids.return_value = []

        assert await use_case(tutor_id, []) == []


class TestGetMaterialDownloadUrl:
    @pytest.fixture
    def use_case(self, material_storage, get_material) -> GetMaterialDownloadUrlUseCase:
        return GetMaterialDownloadUrlUseCase(material_storage, get_material)

    # GIVEN a material of the tutor
    # WHEN the tutor asks for a download link
    # THEN the link is signed for the stored file under its original name
    async def test_signs_the_stored_file(self, use_case, material_storage, tutor_id, material):
        url = await use_case(tutor_id, material.id)

        assert url == material_storage.generate_presigned_download_url.return_value

        material_storage.generate_presigned_download_url.assert_awaited_once_with(
            material.s3_object_key, material.file_name
        )

    # GIVEN a material that the tutor does not have
    # WHEN the tutor asks for a download link
    # THEN the material is reported as not found, and no link is signed
    async def test_signs_nothing_when_the_tutor_has_no_such_material(
        self, use_case, material_repo, material_storage, tutor_id, material
    ):
        material_repo.get_for_tutor.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, material.id)

        material_storage.generate_presigned_download_url.assert_not_awaited()


class TestUpdateMaterial:
    @pytest.fixture
    def use_case(self, uow, material_repo, category_repo, get_material) -> UpdateMaterialUseCase:
        return UpdateMaterialUseCase(uow, material_repo, category_repo, get_material)

    # GIVEN a material of the tutor
    # WHEN the tutor sends a new title and description
    # THEN both are stored and saved
    async def test_replaces_the_editable_fields(
        self, use_case, material_repo, uow, tutor_id, material
    ):
        updated = await use_case(
            tutor_id,
            material.id,
            UpdateMaterialCommand(title="Past simple", description="Bring the workbook"),
        )

        assert updated.title == "Past simple"
        assert updated.description == "Bring the workbook"
        material_repo.update.assert_awaited_once_with(updated)
        uow.commit.assert_awaited_once()

    # GIVEN a material with a description and a category
    # WHEN the tutor sends no fields
    # THEN every field keeps its value, and the category is not looked up
    async def test_keeps_the_fields_left_out(
        self, use_case, material_repo, category_repo, tutor_id, material, category
    ):
        material_repo.get_for_tutor.return_value = material.model_copy(
            update={"description": "Bring the workbook", "category_id": category.id}
        )

        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand())

        assert (updated.title, updated.description, updated.category_id) == (
            material.title,
            "Bring the workbook",
            category.id,
        )
        category_repo.exists.assert_not_awaited()

    # GIVEN a material with a description or a category
    # WHEN the tutor sends this field as null
    # THEN the field is cleared
    @pytest.mark.parametrize(
        ("field", "stored"),
        [("description", "Bring the workbook"), ("category_id", MaterialCategoryId(uuid4()))],
        ids=["description", "category"],
    )
    async def test_clears_an_optional_field_sent_as_null(
        self, use_case, material_repo, tutor_id, material, field, stored
    ):
        material_repo.get_for_tutor.return_value = material.model_copy(update={field: stored})

        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(**{field: None}))

        assert getattr(updated, field) is None

    # GIVEN a material without a category and a category of the tutor
    # WHEN the tutor moves the material to this category
    # THEN the material belongs to it, and the category is checked for this tutor
    async def test_moves_the_material_to_the_category(
        self, use_case, category_repo, tutor_id, material, category
    ):
        updated = await use_case(
            tutor_id, material.id, UpdateMaterialCommand(category_id=category.id)
        )

        assert updated.category_id == category.id
        category_repo.exists.assert_awaited_once_with(tutor_id, category.id)

    # GIVEN a category that the tutor does not have
    # WHEN the tutor moves a material to it
    # THEN the category is reported as not found, and nothing is stored
    async def test_rejects_an_unknown_category(
        self, use_case, category_repo, material_repo, tutor_id, material
    ):
        category_repo.exists.return_value = False

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id,
                material.id,
                UpdateMaterialCommand(category_id=MaterialCategoryId(uuid4())),
            )

        material_repo.update.assert_not_awaited()

    # GIVEN a material that the tutor does not have
    # WHEN the tutor changes its title
    # THEN the material is reported as not found, and nothing is stored
    async def test_writes_nothing_when_the_tutor_has_no_such_material(
        self, use_case, material_repo, uow, tutor_id, material
    ):
        material_repo.get_for_tutor.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, material.id, UpdateMaterialCommand(title="Past"))

        material_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestDeleteMaterial:
    @pytest.fixture
    def use_case(self, uow, material_repo, material_storage, get_material) -> DeleteMaterialUseCase:
        return DeleteMaterialUseCase(uow, material_repo, material_storage, get_material)

    # GIVEN a material of the tutor
    # WHEN the tutor deletes it
    # THEN its file and its row are removed, and the change is saved
    async def test_removes_the_material_and_its_file(
        self, use_case, material_repo, material_storage, uow, tutor_id, material
    ):
        await use_case(tutor_id, material.id)

        material_storage.delete_object.assert_awaited_once_with(material.s3_object_key)
        material_repo.delete.assert_awaited_once_with(material.id)
        uow.commit.assert_awaited_once()

    # GIVEN a file storage that is unavailable
    # WHEN the tutor deletes a material
    # THEN the error is passed on, and the row stays
    async def test_keeps_the_row_when_the_file_cannot_be_removed(
        self, use_case, material_repo, material_storage, tutor_id, material
    ):
        material_storage.delete_object.side_effect = StorageUnavailableError(
            "storage delete failed"
        )

        with pytest.raises(StorageUnavailableError):
            await use_case(tutor_id, material.id)

        material_repo.delete.assert_not_awaited()

    # GIVEN a material that the tutor does not have
    # WHEN the tutor deletes it
    # THEN the material is reported as not found, and neither the file nor the row is removed
    async def test_removes_nothing_when_the_tutor_has_no_such_material(
        self, use_case, material_repo, material_storage, uow, tutor_id, material
    ):
        material_repo.get_for_tutor.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, material.id)

        material_storage.delete_object.assert_not_awaited()
        material_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
