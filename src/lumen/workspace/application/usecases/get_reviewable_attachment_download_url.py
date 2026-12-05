from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.storage import FileStorage
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId, UserId
from lumen.workspace.application.usecases.get_reviewable_submission import (
    GetReviewableSubmissionUseCase,
)
from lumen.workspace.domain.interfaces.repositories import HomeworkSubmissionRepository


class GetReviewableAttachmentDownloadUrlUseCase:
    def __init__(
        self,
        submission_repo: HomeworkSubmissionRepository,
        storage: FileStorage,
        get_reviewable_submission: GetReviewableSubmissionUseCase,
    ) -> None:
        self.submission_repo = submission_repo
        self.storage = storage
        self.get_reviewable_submission = get_reviewable_submission

    async def __call__(
        self,
        tutor_id: UserId,
        homework_id: HomeworkId,
        submission_id: HomeworkSubmissionId,
        attachment_id: SubmissionAttachmentId,
    ) -> str:
        view = await self.get_reviewable_submission(tutor_id, homework_id, submission_id)
        attachment = await self.submission_repo.get_attachment(view.submission.id, attachment_id)
        if attachment is None:
            raise ResourceNotFoundError("Submission attachment", attachment_id)
        if attachment.s3_object_key is None:
            raise InvalidInputError("A link has nothing to download")
        return await self.storage.generate_presigned_download_url(
            attachment.s3_object_key, attachment.name or "download"
        )
