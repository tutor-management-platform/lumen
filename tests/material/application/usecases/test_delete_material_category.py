from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.usecases import DeleteMaterialCategoryUseCase
from lumen.shared.domain.ids import MaterialCategoryId


@pytest.fixture
def use_case(uow, category_repo, get_category) -> DeleteMaterialCategoryUseCase:
    return DeleteMaterialCategoryUseCase(uow, category_repo, get_category)


class TestDeleteMaterialCategory:
    async def test_removes_the_category(self, use_case, category_repo, uow, tutor_id, category):
        await use_case(tutor_id, category.id)

        category_repo.delete.assert_awaited_once_with(category.id)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_unknown_category(self, use_case, category_repo, tutor_id):
        category_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialCategoryId(uuid4()))

        category_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_category(
        self, use_case, category_repo, other_tutor_id, category
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, category.id)

        category_repo.delete.assert_not_awaited()
