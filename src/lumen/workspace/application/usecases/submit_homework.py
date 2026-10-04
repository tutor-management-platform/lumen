import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.workspace.application.dto.homework_submission import (
    AttachmentUpload,
    SubmissionReceipt,
    SubmitHomeworkCommand,
)
from lumen.workspace.domain.entities import HomeworkSubmission, SubmissionAttachment
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository

log = logging.getLogger(__name__)


class SubmitHomeworkUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_assigned_homework: UseCase[[UserId, HomeworkId], Homework],
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_assigned_homework = get_assigned_homework

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, command: SubmitHomeworkCommand
    ) -> SubmissionReceipt:
        homework = await self.get_assigned_homework(student_id, homework_id)
        previous = await self.submission_repo.get(homework_id, student_id)
        previous_attachments = {a.id: a for a in previous.attachments} if previous else {}

        kept_ids = list(dict.fromkeys(command.kept_attachment_ids))
        unknown = set(kept_ids) - previous_attachments.keys()
        if unknown:
            raise InvalidInputError(f"Unknown attachments: {', '.join(map(str, sorted(unknown)))}")

        uploads: list[AttachmentUpload] = []
        attachments = [previous_attachments[id_] for id_ in kept_ids]
        for new in command.new_attachments:
            upload = await self.storage.generate_presigned_upload_url(
                f"homework-submissions/{homework_id}/{student_id}",
                new.file_name,
                new.mime_type,
                new.file_size_bytes,
            )
            attachment = SubmissionAttachment(
                file_name=new.file_name,
                mime_type=new.mime_type,
                file_size_bytes=new.file_size_bytes,
                s3_object_key=upload.key,
            )
            attachments.append(attachment)
            uploads.append(AttachmentUpload(attachment_id=attachment.id, upload=upload))

        if previous is None:
            submission = HomeworkSubmission.submit(
                homework_id, student_id, homework.due_date, command.answer, attachments
            )
            await self.submission_repo.create(submission)
        else:
            submission = previous.replace(homework.due_date, command.answer, attachments)
            await self.submission_repo.update(submission)
        await self.uow.commit()

        dropped = previous_attachments.keys() - set(kept_ids)
        for attachment_id in dropped:
            key = previous_attachments[attachment_id].s3_object_key
            try:
                await self.storage.delete_object(key)
            except StorageUnavailableError:
                log.warning("Left a replaced submission attachment in storage: %s", key)

        return SubmissionReceipt(submission=submission, uploads=uploads)
