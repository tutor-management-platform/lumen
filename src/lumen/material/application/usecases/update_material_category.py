from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError
from lumen.core.usecase import UseCase
from lumen.material.application.dto import UpdateMaterialCategoryCommand
from lumen.material.domain.entities import MaterialCategory
from lumen.material.domain.interfaces.repositories import MaterialCategoryRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class UpdateMaterialCategoryUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        category_repo: MaterialCategoryRepository,
        get_category: UseCase[[UserId, MaterialCategoryId], MaterialCategory],
    ) -> None:
        self.uow = uow
        self.category_repo = category_repo
        self.get_category = get_category

    async def __call__(
        self,
        tutor_id: UserId,
        category_id: MaterialCategoryId,
        command: UpdateMaterialCategoryCommand,
    ) -> MaterialCategory:
        category = await self.get_category(tutor_id, category_id)

        changes = command.model_dump(exclude_unset=True)
        name = changes.get("name") or category.name

        if name.lower() != category.name.lower() and await self.category_repo.exists_with_name(
            tutor_id, name
        ):
            raise ResourceAlreadyExistsError("Material category", name)

        category.update(name=name, color=changes.get("color") or category.color)
        await self.category_repo.update(category)
        await self.uow.commit()

        return category
