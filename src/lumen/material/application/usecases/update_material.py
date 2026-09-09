from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.material.application.dto import UpdateMaterialCommand
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import (
    MaterialCategoryRepository,
    MaterialRepository,
)
from lumen.shared.domain.ids import MaterialId, UserId


class UpdateMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        category_repo: MaterialCategoryRepository,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.category_repo = category_repo
        self.get_material = get_material

    async def __call__(
        self, tutor_id: UserId, material_id: MaterialId, command: UpdateMaterialCommand
    ) -> Material:
        material = await self.get_material(tutor_id, material_id)

        if command.category_id is not None and not await self.category_repo.exists(
            tutor_id, command.category_id
        ):
            raise ResourceNotFoundError("Material category", command.category_id)

        changes = command.model_dump(exclude_unset=True)
        material.update(
            title=changes.get("title") or material.title,
            description=changes.get("description", material.description),
            category_id=changes.get("category_id", material.category_id),
        )
        await self.material_repo.update(material)
        await self.uow.commit()

        return material
