from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.dto import UpdateMaterialCommand
from lumen.material.application.usecases import UpdateMaterialUseCase
from lumen.shared.domain.ids import MaterialCategoryId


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

    async def test_keeps_the_fields_left_out_and_a_title_sent_as_null(
        self, use_case, material_repo, tutor_id, material, category
    ):
        material_repo.get_by_id.return_value = material.model_copy(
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
        material_repo.get_by_id.return_value = material.model_copy(update={field: stored})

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

    async def test_rejects_another_tutors_material(
        self, use_case, material_repo, other_tutor_id, material
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, material.id, UpdateMaterialCommand(title="Past"))

        material_repo.update.assert_not_awaited()
