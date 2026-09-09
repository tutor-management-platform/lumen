from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import MaterialRepository
from lumen.shared.domain.ids import MaterialId, UserId


class DeleteMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        storage: FileStorage,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.storage = storage
        self.get_material = get_material

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> None:
        material = await self.get_material(tutor_id, material_id)

        await self.storage.delete_object(material.s3_object_key)
        await self.material_repo.delete(material_id)
        await self.uow.commit()
