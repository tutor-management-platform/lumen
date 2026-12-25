import pytest

from lumen.material.application.materials import GetMaterialsByIdsUseCase


@pytest.fixture
def use_case(material_repo) -> GetMaterialsByIdsUseCase:
    return GetMaterialsByIdsUseCase(material_repo)


class TestGetMaterialsByIds:
    async def test_asks_the_repository_for_the_tutors_materials(
        self, use_case, material_repo, tutor_id, material
    ):
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id]) == [material]
        material_repo.get_by_ids.assert_awaited_once_with(tutor_id, [material.id])

    async def test_keeps_the_order_of_the_requested_ids(
        self, use_case, material_repo, tutor_id, make_material
    ):
        first = make_material(title="First")
        second = make_material(title="Second")
        material_repo.get_by_ids.return_value = [first, second]

        listed = await use_case(tutor_id, [second.id, first.id])

        assert listed == [second, first]

    async def test_drops_ids_the_repository_did_not_return(
        self, use_case, material_repo, tutor_id, material, make_material
    ):
        missing = make_material(title="Someone else's")
        material_repo.get_by_ids.return_value = [material]

        assert await use_case(tutor_id, [material.id, missing.id]) == [material]

    async def test_returns_nothing_without_ids(self, use_case, material_repo, tutor_id):
        material_repo.get_by_ids.return_value = []

        assert await use_case(tutor_id, []) == []
