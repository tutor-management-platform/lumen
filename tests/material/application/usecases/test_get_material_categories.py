import pytest

from lumen.material.application.categories import GetMaterialCategoriesUseCase


@pytest.fixture
def use_case(category_repo) -> GetMaterialCategoriesUseCase:
    return GetMaterialCategoriesUseCase(category_repo)


class TestGetMaterialCategories:
    async def test_returns_the_categories_of_the_tutor(
        self, use_case, category_repo, tutor_id, category
    ):
        category_repo.list_by_tutor.return_value = [category]

        assert await use_case(tutor_id) == [category]
        category_repo.list_by_tutor.assert_awaited_once_with(tutor_id)
