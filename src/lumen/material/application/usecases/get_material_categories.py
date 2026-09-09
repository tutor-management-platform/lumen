from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.shared.domain.ids import UserId


class GetMaterialCategoriesUseCase:
    def __init__(self, category_repo: MaterialCategoryRepository) -> None:
        self.category_repo = category_repo

    async def __call__(self, tutor_id: UserId) -> list[MaterialCategory]:
        return await self.category_repo.list_by_tutor(tutor_id)
