from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.dto import CreateMaterialCommand
from lumen.material.application.usecases import CreateMaterialUseCase
from lumen.shared.domain.ids import MaterialCategoryId


@pytest.fixture
def use_case(uow, material_repo, category_repo, material_storage) -> CreateMaterialUseCase:
    return CreateMaterialUseCase(uow, material_repo, category_repo, material_storage)


@pytest.fixture
def command() -> CreateMaterialCommand:
    return CreateMaterialCommand(
        title="Present perfect",
        file_name="present-perfect.pdf",
        mime_type="application/pdf",
        file_size_bytes=24_576,
    )


class TestCreateMaterial:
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
