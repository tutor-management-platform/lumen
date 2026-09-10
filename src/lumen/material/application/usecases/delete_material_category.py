from lumen.core.db.uow import UnitOfWork
from lumen.core.usecase import UseCase
from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class DeleteMaterialCategoryUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        category_repo: MaterialCategoryRepository,
        get_category: UseCase[[UserId, MaterialCategoryId], MaterialCategory],
    ) -> None:
        self.uow = uow
        self.category_repo = category_repo
        self.get_category = get_category

    async def __call__(self, tutor_id: UserId, category_id: MaterialCategoryId) -> None:
        await self.get_category(tutor_id, category_id)

        await self.category_repo.delete(category_id)
        await self.uow.commit()
