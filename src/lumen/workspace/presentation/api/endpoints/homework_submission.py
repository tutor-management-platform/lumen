from fastapi import APIRouter, status

from lumen.identity.presentation.api import CurrentStudentId
from lumen.shared.domain.ids import HomeworkId, SubmissionAttachmentId
from lumen.workspace.presentation.api.dependencies import (
    AddSubmissionAttachmentUseCaseDep,
    GetHomeworkSubmissionUseCaseDep,
    GetSubmissionAttachmentDownloadUrlUseCaseDep,
    RemoveSubmissionAttachmentUseCaseDep,
    SubmitHomeworkUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.homework_attachment import (
    HomeworkAttachmentDownloadResponse,
)
from lumen.workspace.presentation.api.schemas.homework_submission import (
    AddedSubmissionAttachmentResponse,
    AddSubmissionAttachmentRequest,
    HomeworkSubmissionResponse,
    SubmitHomeworkRequest,
)

router = APIRouter(prefix="/homeworks/{homework_id}/submission", tags=["homework submissions"])


@router.get("")
async def get_homework_submission(
    homework_id: HomeworkId,
    student_id: CurrentStudentId,
    use_case: GetHomeworkSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(await use_case(student_id, homework_id))


@router.post("/attachments", status_code=status.HTTP_201_CREATED)
async def add_submission_attachment(
    homework_id: HomeworkId,
    request: AddSubmissionAttachmentRequest,
    student_id: CurrentStudentId,
    use_case: AddSubmissionAttachmentUseCaseDep,
) -> AddedSubmissionAttachmentResponse:
    return AddedSubmissionAttachmentResponse.of(
        await use_case(student_id, homework_id, request.to_command())
    )


@router.get("/attachments/{attachment_id}/download-url")
async def get_submission_attachment_download_url(
    homework_id: HomeworkId,
    attachment_id: SubmissionAttachmentId,
    student_id: CurrentStudentId,
    use_case: GetSubmissionAttachmentDownloadUrlUseCaseDep,
) -> HomeworkAttachmentDownloadResponse:
    return HomeworkAttachmentDownloadResponse(
        url=await use_case(student_id, homework_id, attachment_id)
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_submission_attachment(
    homework_id: HomeworkId,
    attachment_id: SubmissionAttachmentId,
    student_id: CurrentStudentId,
    use_case: RemoveSubmissionAttachmentUseCaseDep,
) -> None:
    await use_case(student_id, homework_id, attachment_id)


@router.post("/submit")
async def submit_homework(
    homework_id: HomeworkId,
    request: SubmitHomeworkRequest,
    student_id: CurrentStudentId,
    use_case: SubmitHomeworkUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(
        await use_case(student_id, homework_id, request.to_command())
    )
