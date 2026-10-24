import logging

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidStateError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, SubmissionAttachmentId, UserId
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository

log = logging.getLogger(__name__)


class RemoveSubmissionAttachmentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.uow = uow
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_student_homework = get_student_homework

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, attachment_id: SubmissionAttachmentId
    ) -> None:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.membership_id)
        attachment = (
            await self.submission_repo.get_attachment(submission.id, attachment_id)
            if submission is not None
            else None
        )
        if submission is None or attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        if submission.is_reviewed:
            raise InvalidStateError("A reviewed submission can no longer change")

        await self.submission_repo.delete_attachment(attachment.id)
        await self.uow.commit()
        if attachment.s3_object_key is not None:
            try:
                await self.storage.delete_object(attachment.s3_object_key)
            except StorageUnavailableError:
                log.warning(
                    "Left a removed submission file in storage: %s", attachment.s3_object_key
                )
