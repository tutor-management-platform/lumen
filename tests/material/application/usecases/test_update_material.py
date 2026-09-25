from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.dto import UpdateMaterialCommand
from lumen.material.application.usecases import UpdateMaterialUseCase
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId


@pytest.fixture
def use_case(uow, material_repo, category_repo, get_material) -> UpdateMaterialUseCase:
    return UpdateMaterialUseCase(uow, material_repo, category_repo, get_material)


class TestUpdateMaterial:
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

    async def test_keeps_the_stored_file_untouched(self, use_case, tutor_id, material):
        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(title="Past simple"))

        assert updated.file_name == material.file_name
        assert updated.s3_object_key == material.s3_object_key
        assert updated.file_size_bytes == material.file_size_bytes

    async def test_keeps_the_untouched_fields(self, use_case, tutor_id, material):
        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand())

        assert updated.title == material.title
        assert updated.description == material.description
        assert updated.category_id == material.category_id

    async def test_clears_the_description(self, use_case, material_repo, tutor_id, material):
        material_repo.get_by_id.return_value = material.model_copy(
            update={"description": "Bring the workbook"}
        )

        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(description=None))

        assert updated.description is None

    async def test_detaches_the_material_from_its_category(
        self, use_case, material_repo, tutor_id, material, category
    ):
        material_repo.get_by_id.return_value = material.model_copy(
            update={"category_id": category.id}
        )

        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(category_id=None))

        assert updated.category_id is None

    async def test_keeps_the_title_of_a_blanked_out_request(self, use_case, tutor_id, material):
        updated = await use_case(tutor_id, material.id, UpdateMaterialCommand(title=None))

        assert updated.title == material.title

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

    async def test_rejects_an_unknown_material(self, use_case, material_repo, tutor_id):
        material_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialId(uuid4()), UpdateMaterialCommand(title="Past"))

        material_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_material(
        self, use_case, material_repo, other_tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, material.id, UpdateMaterialCommand(title="Past"))

        material_repo.update.assert_not_awaited()
