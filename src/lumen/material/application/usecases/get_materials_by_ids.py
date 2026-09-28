from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import MaterialRepository
from lumen.shared.domain.ids import MaterialId, UserId


class GetMaterialsByIdsUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(self, tutor_id: UserId, material_ids: list[MaterialId]) -> list[Material]:
        materials = await self.material_repo.get_by_ids(tutor_id, material_ids)
        by_id = {material.id: material for material in materials}
        return [by_id[material_id] for material_id in material_ids if material_id in by_id]
