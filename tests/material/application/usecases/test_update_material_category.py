from uuid import uuid4

import pytest

from lumen.core.errors import ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.material.application.dto import UpdateMaterialCategoryCommand
from lumen.material.application.usecases import UpdateMaterialCategoryUseCase
from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId


@pytest.fixture
def use_case(uow, category_repo, get_category) -> UpdateMaterialCategoryUseCase:
    return UpdateMaterialCategoryUseCase(uow, category_repo, get_category)


class TestUpdateMaterialCategory:
    async def test_renames_the_category(self, use_case, category_repo, uow, tutor_id, category):
        renamed = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
        )

        assert renamed.name == "Vocabulary"
        category_repo.update.assert_awaited_once_with(renamed)
        uow.commit.assert_awaited_once()

    async def test_rejects_a_name_another_category_already_uses(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary"))

        category_repo.update.assert_not_awaited()

    async def test_accepts_a_new_casing_of_the_current_name(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.exists_with_name.return_value = True

        renamed = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name=category.name.upper())
        )

        assert renamed.name == category.name.upper()

    async def test_recolours_the_category(self, use_case, category_repo, tutor_id, category):
        updated = await use_case(
            tutor_id,
            category.id,
            UpdateMaterialCategoryCommand(color=MaterialCategoryColor.VIOLET),
        )

        assert updated.color is MaterialCategoryColor.VIOLET
        assert updated.name == category.name
        category_repo.exists_with_name.assert_not_awaited()

    async def test_keeps_the_colour_a_rename_leaves_out(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.get_by_id.return_value = category.model_copy(
            update={"color": MaterialCategoryColor.AMBER}
        )

        updated = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
        )

        assert updated.color is MaterialCategoryColor.AMBER

    async def test_rejects_an_unknown_category(self, use_case, category_repo, tutor_id):
        category_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id,
                MaterialCategoryId(uuid4()),
                UpdateMaterialCategoryCommand(name="Vocabulary"),
            )

        category_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_category(
        self, use_case, category_repo, other_tutor_id, category
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
            )

        category_repo.update.assert_not_awaited()
