from dataclasses import dataclass

from pydantic import MISSING, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.material.domain.category import MaterialCategory, MaterialCategoryColor
from lumen.material.domain.ports import MaterialCategoryRepository
from lumen.shared.domain.ids import MaterialCategoryId, UserId
from lumen.shared.errors import ResourceAlreadyExistsError


class CreateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE


class UpdateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | MISSING = Field(default=MISSING, min_length=1, max_length=100)
    color: MaterialCategoryColor | MISSING = MISSING


@dataclass(frozen=True, slots=True)
class CreateMaterialCategoryUseCase:
    uow: UnitOfWork
    category_repo: MaterialCategoryRepository

    async def __call__(
        self, tutor_id: UserId, command: CreateMaterialCategoryCommand
    ) -> MaterialCategory:
        if await self.category_repo.exists_with_name(tutor_id, command.name):
            raise ResourceAlreadyExistsError("Material category", command.name)

        category = MaterialCategory(tutor_id=tutor_id, name=command.name, color=command.color)
        await self.category_repo.create(category)
        await self.uow.commit()

        return category


@dataclass(frozen=True, slots=True)
class GetMaterialCategoryUseCase:
    category_repo: MaterialCategoryRepository

    async def __call__(self, tutor_id: UserId, category_id: MaterialCategoryId) -> MaterialCategory:
        return await self.category_repo.get_for_tutor(tutor_id, category_id)


@dataclass(frozen=True, slots=True)
class GetMaterialCategoriesUseCase:
    category_repo: MaterialCategoryRepository

    async def __call__(self, tutor_id: UserId) -> list[MaterialCategory]:
        return await self.category_repo.list_for_tutor(tutor_id)


@dataclass(frozen=True, slots=True)
class UpdateMaterialCategoryUseCase:
    uow: UnitOfWork
    category_repo: MaterialCategoryRepository
    get_category: GetMaterialCategoryUseCase

    async def __call__(
        self,
        tutor_id: UserId,
        category_id: MaterialCategoryId,
        command: UpdateMaterialCategoryCommand,
    ) -> MaterialCategory:
        category = await self.get_category(tutor_id, category_id)

        name = command.name if command.name is not MISSING else category.name
        if name.lower() != category.name.lower() and await self.category_repo.exists_with_name(
            tutor_id, name
        ):
            raise ResourceAlreadyExistsError("Material category", name)

        category.update(
            name=name, color=command.color if command.color is not MISSING else category.color
        )
        await self.category_repo.update(category)
        await self.uow.commit()

        return category


@dataclass(frozen=True, slots=True)
class DeleteMaterialCategoryUseCase:
    uow: UnitOfWork
    category_repo: MaterialCategoryRepository
    get_category: GetMaterialCategoryUseCase

    async def __call__(self, tutor_id: UserId, category_id: MaterialCategoryId) -> None:
        await self.get_category(tutor_id, category_id)

        await self.category_repo.delete(category_id)
        await self.uow.commit()
