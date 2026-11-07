from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, SubmissionAttachmentId, UserId
from lumen.workspace.application.usecases.get_student_homework import GetStudentHomeworkUseCase
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GetSubmissionAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_student_homework: GetStudentHomeworkUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_student_homework = get_student_homework

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, attachment_id: SubmissionAttachmentId
    ) -> str:
        student_homework = await self.get_student_homework(student_id, homework_id)
        submission = await self.submission_repo.get(homework_id, student_homework.tutor_student_id)
        attachment = (
            await self.submission_repo.get_attachment(submission.id, attachment_id)
            if submission is not None
            else None
        )
        if attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        if attachment.s3_object_key is None:
            raise InvalidInputError("A link has nothing to download")
        return await self.storage.generate_presigned_download_url(
            attachment.s3_object_key, attachment.name or "download"
        )
