import logging
from uuid import UUID

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId, UserId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
)

log = logging.getLogger(__name__)


class DetachFromHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        attachment_repo: HomeworkAttachmentRepository,
        homework_material_repo: HomeworkMaterialRepository,
        storage: FileStorage,
        get_owned_homework: UseCase[[UserId, HomeworkId], Homework],
    ) -> None:
        self.uow = uow
        self.attachment_repo = attachment_repo
        self.homework_material_repo = homework_material_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, attachment_id: UUID
    ) -> None:
        await self.get_owned_homework(tutor_id, homework_id)

        upload = await self.attachment_repo.get(homework_id, HomeworkAttachmentId(attachment_id))
        if upload is None:
            await self.homework_material_repo.delete(homework_id, MaterialId(attachment_id))
            await self.uow.commit()
            return

        await self.attachment_repo.delete(upload.id)
        await self.uow.commit()
        if upload.s3_object_key is not None:
            try:
                await self.storage.delete_object(upload.s3_object_key)
            except StorageUnavailableError:
                log.warning("Left a detached homework file in storage: %s", upload.s3_object_key)
