from fastapi import APIRouter

from lumen.identity.presentation.api import CurrentStudentId
from lumen.shared.domain.ids import HomeworkId, SubmissionAttachmentId
from lumen.workspace.presentation.api.dependencies import (
    GetHomeworkSubmissionUseCaseDep,
    GetSubmissionAttachmentDownloadUrlUseCaseDep,
    SubmitHomeworkUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.homework_submission import (
    AttachmentDownloadResponse,
    HomeworkSubmissionResponse,
    SubmissionReceiptResponse,
    SubmitHomeworkRequest,
)

router = APIRouter(prefix="/homeworks/{homework_id}/submission", tags=["homework submissions"])


@router.put("")
async def submit_homework(
    homework_id: HomeworkId,
    request: SubmitHomeworkRequest,
    student_id: CurrentStudentId,
    use_case: SubmitHomeworkUseCaseDep,
) -> SubmissionReceiptResponse:
    return SubmissionReceiptResponse.of(
        await use_case(student_id, homework_id, request.to_command())
    )


@router.get("")
async def get_homework_submission(
    homework_id: HomeworkId,
    student_id: CurrentStudentId,
    use_case: GetHomeworkSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(await use_case(student_id, homework_id))


@router.get("/attachments/{attachment_id}/download-url")
async def get_submission_attachment_download_url(
    homework_id: HomeworkId,
    attachment_id: SubmissionAttachmentId,
    student_id: CurrentStudentId,
    use_case: GetSubmissionAttachmentDownloadUrlUseCaseDep,
) -> AttachmentDownloadResponse:
    return AttachmentDownloadResponse(url=await use_case(student_id, homework_id, attachment_id))
