from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import MaterialRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class GetMaterialsUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(
        self,
        tutor_id: UserId,
        category_id: MaterialCategoryId | None,
        page_request: PageRequest,
    ) -> PageResponse[Material]:
        total = await self.material_repo.count_by_tutor(tutor_id, category_id)
        materials = await self.material_repo.list_by_tutor(
            tutor_id, category_id, page_request.limit, page_request.offset
        )
        return PageResponse.of(materials, page_request, total)
