from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.material.application.materials import GetMaterialUseCase
from lumen.shared.domain.ids import MaterialId


@pytest.fixture
def use_case(material_repo) -> GetMaterialUseCase:
    return GetMaterialUseCase(material_repo)


class TestGetMaterial:
    async def test_returns_the_material(self, use_case, tutor_id, material):
        assert await use_case(tutor_id, material.id) == material

    async def test_rejects_an_unknown_material(self, use_case, material_repo, tutor_id):
        material_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, MaterialId(uuid4()))

    async def test_rejects_another_tutors_material(self, use_case, other_tutor_id, material):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, material.id)
