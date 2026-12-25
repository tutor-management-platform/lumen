import pytest

from lumen.core.schemas.pagination import PageRequest
from lumen.material.application.materials import GetMaterialsUseCase


@pytest.fixture
def use_case(material_repo) -> GetMaterialsUseCase:
    return GetMaterialsUseCase(material_repo)


class TestGetMaterials:
    async def test_returns_a_page_of_materials(self, use_case, material_repo, tutor_id, material):
        material_repo.list_by_tutor.return_value = [material]
        material_repo.count_by_tutor.return_value = 1

        page = await use_case(tutor_id, None, PageRequest(page=0, size=20))

        assert page.content == [material]
        assert page.total_elements == 1
        assert page.total_pages == 1
        material_repo.list_by_tutor.assert_awaited_once_with(tutor_id, None, 20, 0)

    async def test_narrows_the_page_to_the_category(
        self, use_case, material_repo, tutor_id, category
    ):
        material_repo.list_by_tutor.return_value = []
        material_repo.count_by_tutor.return_value = 0

        await use_case(tutor_id, category.id, PageRequest(page=2, size=10))

        material_repo.count_by_tutor.assert_awaited_once_with(tutor_id, category.id)
        material_repo.list_by_tutor.assert_awaited_once_with(tutor_id, category.id, 10, 20)
