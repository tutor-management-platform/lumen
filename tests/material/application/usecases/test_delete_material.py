from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError, StorageUnavailableError
from lumen.material.application.usecases import DeleteMaterialUseCase
from lumen.shared.domain.ids import MaterialId


@pytest.fixture
def use_case(uow, material_repo, material_storage, get_material) -> DeleteMaterialUseCase:
    return DeleteMaterialUseCase(uow, material_repo, material_storage, get_material)


class TestDeleteMaterial:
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

    async def test_rejects_an_unknown_material(
        self, use_case, material_repo, material_storage, tutor_id
    ):
        material_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialId(uuid4()))

        material_storage.delete_object.assert_not_awaited()
        material_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_material(
        self, use_case, material_repo, material_storage, other_tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, material.id)

        material_storage.delete_object.assert_not_awaited()
        material_repo.delete.assert_not_awaited()
