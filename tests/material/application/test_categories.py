from uuid import uuid4

import pytest

from lumen.core.errors import ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.material.application.categories import (
    CreateMaterialCategoryCommand,
    CreateMaterialCategoryUseCase,
    DeleteMaterialCategoryUseCase,
    GetMaterialCategoriesUseCase,
    GetMaterialCategoryUseCase,
    UpdateMaterialCategoryCommand,
    UpdateMaterialCategoryUseCase,
)
from lumen.material.domain.category import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId


class TestCreateMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo) -> CreateMaterialCategoryUseCase:
        return CreateMaterialCategoryUseCase(uow, category_repo)

    async def test_stores_the_category_with_the_chosen_colour(
        self, use_case, category_repo, uow, tutor_id
    ):
        created = await use_case(
            tutor_id,
            CreateMaterialCategoryCommand(name="Grammar", color=MaterialCategoryColor.BLUE),
        )

        assert (created.tutor_id, created.name, created.color) == (
            tutor_id,
            "Grammar",
            MaterialCategoryColor.BLUE,
        )
        category_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()

    async def test_rejects_a_name_the_tutor_already_uses(self, use_case, category_repo, tutor_id):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        category_repo.create.assert_not_awaited()


class TestGetMaterialCategory:
    @pytest.fixture
    def use_case(self, category_repo) -> GetMaterialCategoryUseCase:
        return GetMaterialCategoryUseCase(category_repo)

    async def test_returns_the_category(self, use_case, tutor_id, category):
        assert await use_case(tutor_id, category.id) == category

    async def test_rejects_an_unknown_category(self, use_case, category_repo, tutor_id):
        category_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialCategoryId(uuid4()))

    async def test_rejects_another_tutors_category(self, use_case, other_tutor_id, category):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, category.id)


class TestGetMaterialCategories:
    @pytest.fixture
    def use_case(self, category_repo) -> GetMaterialCategoriesUseCase:
        return GetMaterialCategoriesUseCase(category_repo)

    async def test_returns_the_categories_of_the_tutor(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.list_by_tutor.return_value = [category]

        assert await use_case(tutor_id) == [category]
        category_repo.list_by_tutor.assert_awaited_once_with(tutor_id)


class TestUpdateMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo, get_category) -> UpdateMaterialCategoryUseCase:
        return UpdateMaterialCategoryUseCase(uow, category_repo, get_category)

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

    async def test_rejects_another_tutors_category(
        self, use_case, category_repo, other_tutor_id, category
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
            )

        category_repo.update.assert_not_awaited()


class TestDeleteMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo, get_category) -> DeleteMaterialCategoryUseCase:
        return DeleteMaterialCategoryUseCase(uow, category_repo, get_category)

    async def test_removes_the_category(self, use_case, category_repo, uow, tutor_id, category):
        await use_case(tutor_id, category.id)

        category_repo.delete.assert_awaited_once_with(category.id)
        uow.commit.assert_awaited_once()

    async def test_rejects_another_tutors_category(
        self, use_case, category_repo, other_tutor_id, category
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, category.id)

        category_repo.delete.assert_not_awaited()
