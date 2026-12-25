import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.materials import GetMaterialDownloadUrlUseCase


@pytest.fixture
def use_case(material_storage, get_material) -> GetMaterialDownloadUrlUseCase:
    return GetMaterialDownloadUrlUseCase(material_storage, get_material)


class TestGetMaterialDownloadUrl:
    async def test_signs_the_stored_file(self, use_case, material_storage, tutor_id, material):
        url = await use_case(tutor_id, material.id)

        assert url == material_storage.generate_presigned_download_url.return_value

        material_storage.generate_presigned_download_url.assert_awaited_once_with(
            material.s3_object_key, material.file_name
        )

    async def test_rejects_another_tutors_material(
        self, use_case, material_storage, other_tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, material.id)

        material_storage.generate_presigned_download_url.assert_not_awaited()
