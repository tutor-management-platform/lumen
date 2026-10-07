from uuid import UUID

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId, UserId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums import AttachmentKind
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)


class GetHomeworkAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        storage: FileStorage,
        get_owned_homework: UseCase[[UserId, HomeworkId], Homework],
        get_materials_by_ids: UseCase[[UserId, list[MaterialId]], list[Material]],
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(self, tutor_id: UserId, homework_id: HomeworkId, attachment_id: UUID) -> str:
        await self.get_owned_homework(tutor_id, homework_id)

        upload = await self.attachment_repo.get(homework_id, HomeworkAttachmentId(attachment_id))
        if upload is not None:
            if upload.kind is not AttachmentKind.FILE or upload.s3_object_key is None:
                raise InvalidInputError("A link has nothing to download")
            return await self.storage.generate_presigned_download_url(
                upload.s3_object_key, upload.name or "download"
            )

        material_id = MaterialId(attachment_id)
        materials = (
            await self.get_materials_by_ids(tutor_id, [material_id])
            if await self.homework_material_repo.exists(homework_id, material_id)
            else []
        )
        if not materials:
            raise ResourceNotFoundError("Homework attachment", attachment_id)
        return await self.storage.generate_presigned_download_url(
            materials[0].s3_object_key, materials[0].file_name
        )
