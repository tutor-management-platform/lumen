from uuid import UUID

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.material.application.materials import GetMaterialsByIdsUseCase
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.workspace.application.usecases.get_readable_homework import GetReadableHomeworkUseCase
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
        get_readable_homework: GetReadableHomeworkUseCase,
        get_materials_by_ids: GetMaterialsByIdsUseCase,
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.storage = storage
        self.get_readable_homework = get_readable_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, claims: AccessClaims, homework_id: HomeworkId, attachment_id: UUID
    ) -> str:
        access = await self.get_readable_homework(claims, homework_id)

        upload = await self.attachment_repo.get(homework_id, HomeworkAttachmentId(attachment_id))
        if upload is not None:
            if upload.kind is not AttachmentKind.FILE or upload.s3_object_key is None:
                raise InvalidInputError("A link has nothing to download")
            return await self.storage.generate_presigned_download_url(
                upload.s3_object_key, upload.name or "download"
            )

        material_id = MaterialId(attachment_id)
        materials = (
            await self.get_materials_by_ids(access.tutor_id, [material_id])
            if await self.homework_material_repo.exists(homework_id, material_id)
            else []
        )
        if not materials:
            raise ResourceNotFoundError("Homework attachment", attachment_id)
        return await self.storage.generate_presigned_download_url(
            materials[0].s3_object_key, materials[0].file_name
        )
