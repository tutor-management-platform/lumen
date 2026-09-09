from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.material.application.dto import CreateMaterialCommand, MaterialUpload
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import (
    MaterialCategoryRepository,
    MaterialRepository,
)
from lumen.shared.domain.ids import UserId


class CreateMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        category_repo: MaterialCategoryRepository,
        storage: FileStorage,
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.category_repo = category_repo
        self.storage = storage

    async def __call__(self, tutor_id: UserId, command: CreateMaterialCommand) -> MaterialUpload:
        if command.category_id is not None and not await self.category_repo.exists(
            tutor_id, command.category_id
        ):
            raise ResourceNotFoundError("Material category", command.category_id)

        upload = await self.storage.generate_presigned_upload_url(
            f"materials/{tutor_id}",
            command.file_name,
            command.mime_type,
            command.file_size_bytes,
        )
        material = Material(
            tutor_id=tutor_id,
            title=command.title,
            description=command.description,
            file_name=command.file_name,
            mime_type=command.mime_type,
            file_size_bytes=command.file_size_bytes,
            s3_object_key=upload.key,
            category_id=command.category_id,
        )
        await self.material_repo.create(material)
        await self.uow.commit()

        return MaterialUpload(material=material, upload=upload)
