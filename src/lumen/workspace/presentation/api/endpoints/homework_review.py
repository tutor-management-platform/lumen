from fastapi import APIRouter

from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import HomeworkId, HomeworkSubmissionId, SubmissionAttachmentId
from lumen.workspace.presentation.api.dependencies import (
    GetHomeworkSubmissionsUseCaseDep,
    GetReviewableAttachmentDownloadUrlUseCaseDep,
    GetReviewableSubmissionUseCaseDep,
    GradeSubmissionUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.homework_attachment import (
    HomeworkAttachmentDownloadResponse,
)
from lumen.workspace.presentation.api.schemas.homework_submission import (
    GradeSubmissionRequest,
    HomeworkSubmissionEntryResponse,
    HomeworkSubmissionResponse,
)

router = APIRouter(prefix="/homeworks/{homework_id}/submissions", tags=["homework submissions"])


@router.get("")
async def list_homework_submissions(
    homework_id: HomeworkId,
    tutor_id: CurrentTutorId,
    use_case: GetHomeworkSubmissionsUseCaseDep,
) -> list[HomeworkSubmissionEntryResponse]:
    return [
        HomeworkSubmissionEntryResponse.of(entry) for entry in await use_case(tutor_id, homework_id)
    ]


@router.get("/{submission_id}")
async def get_submission_for_review(
    homework_id: HomeworkId,
    submission_id: HomeworkSubmissionId,
    tutor_id: CurrentTutorId,
    use_case: GetReviewableSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(await use_case(tutor_id, homework_id, submission_id))


@router.put("/{submission_id}/grade")
async def grade_submission(
    homework_id: HomeworkId,
    submission_id: HomeworkSubmissionId,
    request: GradeSubmissionRequest,
    tutor_id: CurrentTutorId,
    use_case: GradeSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(
        await use_case(tutor_id, homework_id, submission_id, request.to_command())
    )


@router.get("/{submission_id}/attachments/{attachment_id}/download-url")
async def get_reviewed_attachment_download_url(
    homework_id: HomeworkId,
    submission_id: HomeworkSubmissionId,
    attachment_id: SubmissionAttachmentId,
    tutor_id: CurrentTutorId,
    use_case: GetReviewableAttachmentDownloadUrlUseCaseDep,
) -> HomeworkAttachmentDownloadResponse:
    return HomeworkAttachmentDownloadResponse(
        url=await use_case(tutor_id, homework_id, submission_id, attachment_id)
    )
