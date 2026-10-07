from lumen.core.usecase import UseCase
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import HomeworkId, MaterialId, UserId
from lumen.workspace.application.dto import HomeworkAttachmentEntry
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)


class GetHomeworkAttachmentsUseCase:
    def __init__(
        self,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        get_owned_homework: UseCase[[UserId, HomeworkId], Homework],
        get_materials_by_ids: UseCase[[UserId, list[MaterialId]], list[Material]],
    ) -> None:
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.get_owned_homework = get_owned_homework
        self.get_materials_by_ids = get_materials_by_ids

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId
    ) -> list[HomeworkAttachmentEntry]:
        await self.get_owned_homework(tutor_id, homework_id)

        uploads = await self.attachment_repo.list_by_homework(homework_id)
        links = await self.homework_material_repo.list_by_homework(homework_id)
        materials = await self.get_materials_by_ids(tutor_id, [link.material_id for link in links])
        attached_at = {link.material_id: link.attached_at for link in links}

        entries = [HomeworkAttachmentEntry.of_upload(upload) for upload in uploads] + [
            HomeworkAttachmentEntry.of_material(material, attached_at[material.id])
            for material in materials
        ]
        return sorted(entries, key=lambda entry: entry.attached_at)
