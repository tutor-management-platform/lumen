from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.material.application.materials import GetMaterialsByIdsUseCase
from lumen.shared.domain.ids import HomeworkId
from lumen.workspace.application.dto import HomeworkAttachmentEntry
from lumen.workspace.application.usecases.get_readable_homework import GetReadableHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)


class GetHomeworkAttachmentsUseCase:
    def __init__(
        self,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        get_readable_homework: GetReadableHomeworkUseCase,
        get_materials_by_ids: GetMaterialsByIdsUseCase,
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.get_readable_homework = get_readable_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, claims: AccessClaims, homework_id: HomeworkId
    ) -> list[HomeworkAttachmentEntry]:
        access = await self.get_readable_homework(claims, homework_id)

        uploads = await self.attachment_repo.list_by_homework(homework_id)
        links = await self.homework_material_repo.list_by_homework(homework_id)
        materials = await self.get_materials_by_ids(
            access.tutor_id, [link.material_id for link in links]
        )
        attached_at = {link.material_id: link.attached_at for link in links}

        entries = [HomeworkAttachmentEntry.of_upload(upload) for upload in uploads] + [
            HomeworkAttachmentEntry.of_material(material, attached_at[material.id])
            for material in materials
        ]
        return sorted(entries, key=lambda entry: entry.attached_at)
