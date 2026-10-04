from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import HomeworkId, SubmissionAttachmentId, UserId
from lumen.workspace.domain.entities import HomeworkSubmission


class GetSubmissionAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        storage: FileStorage,
        get_submission: UseCase[[UserId, HomeworkId], HomeworkSubmission],
    ) -> None:
        self.storage = storage
        self.get_submission = get_submission

    async def __call__(
        self, student_id: UserId, homework_id: HomeworkId, attachment_id: SubmissionAttachmentId
    ) -> str:
        submission = await self.get_submission(student_id, homework_id)
        attachment = next((a for a in submission.attachments if a.id == attachment_id), None)
        if attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        return await self.storage.generate_presigned_download_url(
            attachment.s3_object_key, attachment.file_name
        )
