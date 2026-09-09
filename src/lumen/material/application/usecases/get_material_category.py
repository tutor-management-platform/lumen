from lumen.core.errors import ResourceNotFoundError
from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class GetMaterialCategoryUseCase:
    def __init__(self, category_repo: MaterialCategoryRepository) -> None:
        self.category_repo = category_repo

    async def __call__(self, tutor_id: UserId, category_id: MaterialCategoryId) -> MaterialCategory:
        category = await self.category_repo.get_by_id(category_id)
        if category is None or category.tutor_id != tutor_id:
            raise ResourceNotFoundError("Material category", category_id)

        return category
