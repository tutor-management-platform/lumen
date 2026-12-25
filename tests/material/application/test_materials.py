from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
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
from lumen.shared.pagination import PageRequest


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

    async def test_attaches_the_material_to_the_category(
        self, use_case, category_repo, tutor_id, category, command
    ):
        created = await use_case(tutor_id, command.model_copy(update={"category_id": category.id}))

        assert created.material.category_id == category.id
        category_repo.exists.assert_awaited_once_with(tutor_id, category.id)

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

    async def test_asks_the_repository_for_the_tutors_material(
        self, use_case, material_repo, tutor_id, material
    ):
        assert await use_case(tutor_id, material.id) == material
        material_repo.get_for_tutor.assert_awaited_once_with(tutor_id, material.id)


class TestGetMaterials:
    @pytest.fixture
    def use_case(self, material_repo) -> GetMaterialsUseCase:
        return GetMaterialsUseCase(material_repo)

    async def test_returns_a_page_of_materials(self, use_case, material_repo, tutor_id, material):
        material_repo.list_by_tutor.return_value = [material]
        material_repo.count_by_tutor.return_value = 1

        page = await use_case(tutor_id, None, PageRequest(page=0, size=20))

        assert page.content == [material]
        assert page.total_elements == 1
        assert page.total_pages == 1
        material_repo.list_by_tutor.assert_awaited_once_with(tutor_id, None, 20, 0)

    async def test_narrows_the_page_to_the_category(
        self, use_case, material_repo, tutor_id, category
    ):
        material_repo.list_by_tutor.return_value = []
        material_repo.count_by_tutor.return_value = 0

        await use_case(tutor_id, category.id, PageRequest(page=2, size=10))

        material_repo.count_by_tutor.assert_awaited_once_with(tutor_id, category.id)
        material_repo.list_by_tutor.assert_awaited_once_with(tutor_id, category.id, 10, 20)


class TestGetMaterialsByIds:
    @pytest.fixture
    def use_case(self, material_repo) -> GetMaterialsByIdsUseCase:
        return GetMaterialsByIdsUseCase(material_repo)

    async def test_asks_the_repository_for_the_tutors_materials(
        self, use_case, material_repo, tutor_id, material
    ):
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id]) == [material]
        material_repo.get_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    async def test_keeps_the_order_of_the_requested_ids(
        self, use_case, material_repo, tutor_id, make_material
    ):
        first = make_material(title="First")
        second = make_material(title="Second")
        material_repo.get_by_ids.return_value = [first, second]

        listed = await use_case(tutor_id, [second.id, first.id])

        assert listed == [second, first]

    async def test_drops_ids_the_repository_did_not_return(
        self, use_case, material_repo, tutor_id, material, make_material
    ):
        missing = make_material(title="Someone else's")
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id, missing.id]) == [material]

    async def test_returns_nothing_without_ids(self, use_case, material_repo, tutor_id):
        material_repo.get_by_ids.return_value = []

        assert await use_case(tutor_id, []) == []


class TestGetMaterialDownloadUrl:
    @pytest.fixture
    def use_case(self, material_storage, get_material) -> GetMaterialDownloadUrlUseCase:
        return GetMaterialDownloadUrlUseCase(material_storage, get_material)

    async def test_signs_the_stored_file(self, use_case, material_storage, tutor_id, material):
        url = await use_case(tutor_id, material.id)

        assert url == material_storage.generate_presigned_download_url.return_value

        material_storage.generate_presigned_download_url.assert_awaited_once_with(
            material.s3_object_key, material.file_name
        )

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

    async def test_keeps_the_fields_left_out_and_a_title_sent_as_null(
        self, use_case, material_repo, tutor_id, material, category
    ):
        material_repo.get_for_tutor.return_value = material.model_copy(
            update={"description": "Bring the workbook", "category_id": category.id}
        )

        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(title=None))

        assert (updated.title, updated.description, updated.category_id) == (
            material.title,
            "Bring the workbook",
            category.id,
        )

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

    async def test_moves_the_material_to_the_category(
        self, use_case, category_repo, tutor_id, material, category
    ):
        updated = await use_case(
            tutor_id, material.id, UpdateMaterialCommand(category_id=category.id)
        )

        assert updated.category_id == category.id
        category_repo.exists.assert_awaited_once_with(tutor_id, category.id)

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

    async def test_removes_the_material_and_its_file(
        self, use_case, material_repo, material_storage, uow, tutor_id, material
    ):
        await use_case(tutor_id, material.id)

        material_storage.delete_object.assert_awaited_once_with(material.s3_object_key)
        material_repo.delete.assert_awaited_once_with(material.id)
        uow.commit.assert_awaited_once()

    async def test_keeps_the_row_when_the_file_cannot_be_removed(
        self, use_case, material_repo, material_storage, tutor_id, material
    ):
        material_storage.delete_object.side_effect = StorageUnavailableError(
            "storage delete failed"
        )

        with pytest.raises(StorageUnavailableError):
            await use_case(tutor_id, material.id)

        material_repo.delete.assert_not_awaited()

    async def test_removes_nothing_when_the_tutor_has_no_such_material(
        self, use_case, material_repo, material_storage, uow, tutor_id, material
    ):
        material_repo.get_for_tutor.side_effect = ResourceNotFoundError("Material", material.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, material.id)

        material_storage.delete_object.assert_not_awaited()
        material_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
