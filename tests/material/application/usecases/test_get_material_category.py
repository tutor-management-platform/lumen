from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.categories import GetMaterialCategoryUseCase
from lumen.shared.domain.ids import MaterialCategoryId


@pytest.fixture
def use_case(category_repo) -> GetMaterialCategoryUseCase:
    return GetMaterialCategoryUseCase(category_repo)


class TestGetMaterialCategory:
    async def test_returns_the_category(self, use_case, tutor_id, category):
        assert await use_case(tutor_id, category.id) == category

    async def test_rejects_an_unknown_category(self, use_case, category_repo, tutor_id):
        category_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialCategoryId(uuid4()))

    async def test_rejects_another_tutors_category(self, use_case, other_tutor_id, category):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, category.id)
