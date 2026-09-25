from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError
from lumen.material.application.dto import CreateMaterialCategoryCommand
from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.shared.domain.ids import UserId


class CreateMaterialCategoryUseCase:
    def __init__(self, uow: UnitOfWork, category_repo: MaterialCategoryRepository) -> None:
        self.uow = uow
        self.category_repo = category_repo

    async def __call__(
        self, tutor_id: UserId, command: CreateMaterialCategoryCommand
    ) -> MaterialCategory:
        if await self.category_repo.exists_with_name(tutor_id, command.name):
            raise ResourceAlreadyExistsError("Material category", command.name)

        category = MaterialCategory(tutor_id=tutor_id, name=command.name, color=command.color)
        await self.category_repo.create(category)
        await self.uow.commit()

        return category
