from lumen.core.db.mapper import BaseMapper
from lumen.material.domain.entities import Material
from lumen.material.infrastructure.db.models import MaterialModel


class MaterialMapper(BaseMapper[Material, MaterialModel]):
    def __init__(self) -> None:
        super().__init__(Material, MaterialModel)


material_mapper = MaterialMapper()
