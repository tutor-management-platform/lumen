from lumen.core.errors import ResourceNotFoundError
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import MaterialRepository
from lumen.shared.domain.ids import MaterialId, UserId


class GetMaterialUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> Material:
        material = await self.material_repo.get_by_id(material_id)
        if material is None or material.tutor_id != tutor_id:
            raise ResourceNotFoundError("Material", material_id)

        return material
