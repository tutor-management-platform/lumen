from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import MaterialId, UserId


class GetMaterialDownloadUrlUseCase:
    def __init__(
        self,
        storage: FileStorage,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.storage = storage
        self.get_material = get_material

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> str:
        material = await self.get_material(tutor_id, material_id)
        return await self.storage.generate_presigned_download_url(
            material.s3_object_key, material.file_name
        )
