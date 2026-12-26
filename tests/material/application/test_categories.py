import pytest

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
from lumen.shared.errors import ResourceAlreadyExistsError, ResourceNotFoundError


class TestCreateMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo) -> CreateMaterialCategoryUseCase:
        return CreateMaterialCategoryUseCase(uow, category_repo)

    # GIVEN a tutor without this category
    # WHEN the tutor creates a category with a name and a colour
    # THEN it is stored with both and saved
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

    # GIVEN a tutor who already has a category with this name
    # WHEN the tutor creates another one with the same name
    # THEN the name is refused, and nothing is stored
    async def test_rejects_a_name_the_tutor_already_uses(self, use_case, category_repo, tutor_id):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, CreateMaterialCategoryCommand(name="Grammar"))

        category_repo.create.assert_not_awaited()


class TestGetMaterialCategory:
    @pytest.fixture
    def use_case(self, category_repo) -> GetMaterialCategoryUseCase:
        return GetMaterialCategoryUseCase(category_repo)

    # GIVEN a category of the tutor
    # WHEN the tutor asks for it by id
    # THEN it is read from the repository for this tutor
    async def test_asks_the_repository_for_the_tutors_category(
        self, use_case, category_repo, tutor_id, category
    ):
        assert await use_case(tutor_id, category.id) == category
        category_repo.get_for_tutor.assert_awaited_once_with(tutor_id, category.id)


class TestGetMaterialCategories:
    @pytest.fixture
    def use_case(self, category_repo) -> GetMaterialCategoriesUseCase:
        return GetMaterialCategoriesUseCase(category_repo)

    # GIVEN a tutor with one category
    # WHEN the tutor asks for all categories
    # THEN the list of the repository is returned for this tutor
    async def test_returns_the_categories_of_the_tutor(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.list_for_tutor.return_value = [category]

        assert await use_case(tutor_id) == [category]
        category_repo.list_for_tutor.assert_awaited_once_with(tutor_id)


class TestUpdateMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo, get_category) -> UpdateMaterialCategoryUseCase:
        return UpdateMaterialCategoryUseCase(uow, category_repo, get_category)

    # GIVEN a category named Grammar
    # WHEN the tutor renames it
    # THEN the new name is stored and saved
    async def test_renames_the_category(self, use_case, category_repo, uow, tutor_id, category):
        renamed = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
        )

        assert renamed.name == "Vocabulary"
        category_repo.update.assert_awaited_once_with(renamed)
        uow.commit.assert_awaited_once()

    # GIVEN another category of the tutor that already has the new name
    # WHEN the tutor renames a category to it
    # THEN the name is refused, and nothing is stored
    async def test_rejects_a_name_another_category_already_uses(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.exists_with_name.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary"))

        category_repo.update.assert_not_awaited()

    # GIVEN a category of the tutor
    # WHEN the tutor changes only the case of the letters in its name
    # THEN the name is accepted, although it is already in use by this category
    async def test_accepts_a_new_casing_of_the_current_name(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.exists_with_name.return_value = True

        renamed = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name=category.name.upper())
        )

        assert renamed.name == category.name.upper()

    # GIVEN a category of the tutor
    # WHEN the tutor changes only its colour
    # THEN the colour changes, the name stays, and the name is not checked for duplicates
    async def test_recolours_the_category(self, use_case, category_repo, tutor_id, category):
        updated = await use_case(
            tutor_id,
            category.id,
            UpdateMaterialCategoryCommand(color=MaterialCategoryColor.VIOLET),
        )

        assert updated.color is MaterialCategoryColor.VIOLET
        assert updated.name == category.name
        category_repo.exists_with_name.assert_not_awaited()

    # GIVEN a category with the amber colour
    # WHEN the tutor changes only its name
    # THEN the colour stays amber
    async def test_keeps_the_colour_a_rename_leaves_out(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.get_for_tutor.return_value = category.model_copy(
            update={"color": MaterialCategoryColor.AMBER}
        )

        updated = await use_case(
            tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary")
        )

        assert updated.color is MaterialCategoryColor.AMBER

    # GIVEN a category that the tutor does not have
    # WHEN the tutor renames it
    # THEN the category is reported as not found, and nothing is stored
    async def test_writes_nothing_when_the_tutor_has_no_such_category(
        self, use_case, category_repo, uow, tutor_id, category
    ):
        category_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "Material category", category.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, category.id, UpdateMaterialCategoryCommand(name="Vocabulary"))

        category_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestDeleteMaterialCategory:
    @pytest.fixture
    def use_case(self, uow, category_repo, get_category) -> DeleteMaterialCategoryUseCase:
        return DeleteMaterialCategoryUseCase(uow, category_repo, get_category)

    # GIVEN a category of the tutor
    # WHEN the tutor deletes it
    # THEN it is removed, and the change is saved
    async def test_removes_the_category(self, use_case, category_repo, uow, tutor_id, category):
        await use_case(tutor_id, category.id)

        category_repo.delete.assert_awaited_once_with(category.id)
        uow.commit.assert_awaited_once()

    # GIVEN a category that the tutor does not have
    # WHEN the tutor deletes it
    # THEN the category is reported as not found, and nothing is removed
    async def test_removes_nothing_when_the_tutor_has_no_such_category(
        self, use_case, category_repo, uow, tutor_id, category
    ):
        category_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "Material category", category.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, category.id)

        category_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
