from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import (
    AttachToHomeworkCommand,
    HomeworkAttachmentEntry,
    HomeworkAttachmentUpload,
)
from lumen.workspace.application.usecases.get_owned_homework import GetOwnedHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkAttachmentRepository


class AttachToHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        attachment_repo: HomeworkAttachmentRepository,
        storage: FileStorage,
        get_owned_homework: GetOwnedHomeworkUseCase,
    ) -> None:
        self.uow = uow
        self.attachment_repo = attachment_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: AttachToHomeworkCommand
    ) -> HomeworkAttachmentUpload:
        await self.get_owned_homework(tutor_id, homework_id)

        attachment, upload = await command.prepare(homework_id, self.storage)

        await self.attachment_repo.create(attachment)
        await self.uow.commit()

        return HomeworkAttachmentUpload(
            attachment=HomeworkAttachmentEntry.of_upload(attachment), upload=upload
        )
