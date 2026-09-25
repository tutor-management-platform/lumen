from lumen.core.db.mapper import BaseMapper
from lumen.material.domain.entities import MaterialCategory
from lumen.material.infrastructure.db.models import MaterialCategoryModel


class MaterialCategoryMapper(BaseMapper[MaterialCategory, MaterialCategoryModel]):
    def __init__(self) -> None:
        super().__init__(MaterialCategory, MaterialCategoryModel)


material_category_mapper = MaterialCategoryMapper()
