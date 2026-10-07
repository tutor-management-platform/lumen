from lumen.core.db.uow import UnitOfWork
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto import (
    AttachFileCommand,
    AttachToHomeworkCommand,
    HomeworkAttachmentEntry,
    HomeworkAttachmentUpload,
)
from lumen.workspace.domain.entities import HomeworkAttachment
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import HomeworkAttachmentRepository


class AttachToHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        attachment_repo: HomeworkAttachmentRepository,
        storage: FileStorage,
        get_owned_homework: UseCase[[UserId, HomeworkId], Homework],
    ) -> None:
        self.uow = uow
        self.attachment_repo = attachment_repo
        self.storage = storage
        self.get_owned_homework = get_owned_homework

    async def __call__(
        self, tutor_id: UserId, homework_id: HomeworkId, command: AttachToHomeworkCommand
    ) -> HomeworkAttachmentUpload:
        await self.get_owned_homework(tutor_id, homework_id)

        if isinstance(command, AttachFileCommand):
            upload = await self.storage.generate_presigned_upload_url(
                f"homeworks/{homework_id}",
                command.file_name,
                command.mime_type,
                command.file_size_bytes,
            )
            attachment = HomeworkAttachment(
                homework_id=homework_id,
                kind=command.kind,
                name=command.file_name,
                s3_object_key=upload.key,
                mime_type=command.mime_type,
                file_size_bytes=command.file_size_bytes,
            )
        else:
            upload = None
            attachment = HomeworkAttachment(
                homework_id=homework_id, kind=command.kind, url=command.url, name=command.name
            )

        await self.attachment_repo.create(attachment)
        await self.uow.commit()

        return HomeworkAttachmentUpload(
            attachment=HomeworkAttachmentEntry.of_upload(attachment), upload=upload
        )
