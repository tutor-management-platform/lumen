from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.material.domain.category import MaterialCategory, MaterialCategoryColor
from lumen.material.domain.ports import MaterialCategoryRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class CreateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE


class UpdateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: MaterialCategoryColor | None = None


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


class GetMaterialCategoryUseCase:
    def __init__(self, category_repo: MaterialCategoryRepository) -> None:
        self.category_repo = category_repo

    async def __call__(self, tutor_id: UserId, category_id: MaterialCategoryId) -> MaterialCategory:
        category = await self.category_repo.get_by_id(category_id)
        if category is None or category.tutor_id != tutor_id:
            raise ResourceNotFoundError("Material category", category_id)

        return category


class GetMaterialCategoriesUseCase:
    def __init__(self, category_repo: MaterialCategoryRepository) -> None:
        self.category_repo = category_repo

    async def __call__(self, tutor_id: UserId) -> list[MaterialCategory]:
        return await self.category_repo.list_by_tutor(tutor_id)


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
