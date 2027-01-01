from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation import CurrentClaims, CurrentStudentId, CurrentTutorId
from lumen.shared.domain.ids import (
    HomeworkId,
    HomeworkSubmissionId,
    SubmissionAttachmentId,
    WorkspaceId,
)
from lumen.workspace.application.homeworks import CreateHomeworkCommand, UpdateHomeworkCommand
from lumen.workspace.domain.homework import HomeworkStatus
from lumen.workspace.presentation.dependencies.homework import (
    AddSubmissionAttachmentUseCaseDep,
    AttachMaterialToHomeworkUseCaseDep,
    AttachToHomeworkUseCaseDep,
    CreateHomeworkUseCaseDep,
    DeleteHomeworkUseCaseDep,
    DetachFromHomeworkUseCaseDep,
    GetHomeworkAttachmentDownloadUrlUseCaseDep,
    GetHomeworkAttachmentsUseCaseDep,
    GetHomeworkSubmissionsUseCaseDep,
    GetHomeworkSubmissionUseCaseDep,
    GetHomeworksUseCaseDep,
    GetReadableHomeworkUseCaseDep,
    GetReviewableAttachmentDownloadUrlUseCaseDep,
    GetReviewableSubmissionUseCaseDep,
    GetSubmissionAttachmentDownloadUrlUseCaseDep,
    GradeSubmissionUseCaseDep,
    RemoveSubmissionAttachmentUseCaseDep,
    ReserveHomeworkUploadUseCaseDep,
    ReserveSubmissionUploadUseCaseDep,
    SubmitHomeworkUseCaseDep,
    UpdateHomeworkUseCaseDep,
)
from lumen.workspace.presentation.schemas.homework import (
    AddSubmissionAttachmentRequest,
    AttachHomeworkMaterialRequest,
    AttachToHomeworkRequest,
    CreateHomeworkRequest,
    GradeSubmissionRequest,
    HomeworkAttachmentDownloadResponse,
    HomeworkAttachmentResponse,
    HomeworkResponse,
    HomeworkSubmissionEntryResponse,
    HomeworkSubmissionResponse,
    HomeworkSummaryResponse,
    HomeworkUploadResponse,
    ReserveHomeworkUploadRequest,
    SubmissionAttachmentResponse,
    SubmitHomeworkRequest,
    UpdateHomeworkRequest,
)

homework_router = APIRouter(prefix="/homeworks", tags=["homeworks"])


@homework_router.get("", response_model=PageResponse[HomeworkSummaryResponse])
async def get_homeworks(
    claims: CurrentClaims,
    page_request: PageRequestDep,
    use_case: GetHomeworksUseCaseDep,
    workspace_id: Annotated[WorkspaceId | None, Query(alias="workspaceId")] = None,
    status_filter: Annotated[HomeworkStatus | None, Query(alias="status")] = None,
) -> PageResponse[HomeworkSummaryResponse]:
    page = await use_case(claims, workspace_id, status_filter, page_request)
    return PageResponse.of(
        [HomeworkSummaryResponse.of(item) for item in page.items], page_request, page.total
    )


@homework_router.post("", status_code=status.HTTP_201_CREATED)
async def create_homework(
    request: CreateHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateHomeworkUseCaseDep,
) -> HomeworkResponse:
    command = CreateHomeworkCommand(**request.model_dump())
    homework = await use_case(tutor_id, command)
    return HomeworkResponse.of(homework)


@homework_router.get("/{homework_id}")
async def get_homework(
    homework_id: HomeworkId,
    claims: CurrentClaims,
    use_case: GetReadableHomeworkUseCaseDep,
) -> HomeworkResponse:
    access = await use_case(claims, homework_id)
    return HomeworkResponse.of(access.homework)


@homework_router.patch("/{homework_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_homework(
    homework_id: HomeworkId,
    request: UpdateHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateHomeworkUseCaseDep,
) -> None:
    command = UpdateHomeworkCommand(**request.model_dump())
    await use_case(tutor_id, homework_id, command)


@homework_router.delete("/{homework_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_homework(
    homework_id: HomeworkId,
    tutor_id: CurrentTutorId,
    use_case: DeleteHomeworkUseCaseDep,
) -> None:
    await use_case(tutor_id, homework_id)


attachment_router = APIRouter(prefix="/homeworks/{homework_id}", tags=["homework attachments"])


@attachment_router.post("/attachments/uploads", status_code=status.HTTP_201_CREATED)
async def reserve_homework_upload(
    homework_id: HomeworkId,
    request: ReserveHomeworkUploadRequest,
    tutor_id: CurrentTutorId,
    use_case: ReserveHomeworkUploadUseCaseDep,
) -> HomeworkUploadResponse:
    upload = await use_case(tutor_id, homework_id, request.to_command())
    return HomeworkUploadResponse.model_validate(upload, from_attributes=True)


@attachment_router.post(
    "/attachments", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True
)
async def attach_to_homework(
    homework_id: HomeworkId,
    request: AttachToHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: AttachToHomeworkUseCaseDep,
) -> HomeworkAttachmentResponse:
    entry = await use_case(tutor_id, homework_id, request.to_command())
    return HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)


@attachment_router.post(
    "/materials", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True
)
async def attach_material_to_homework(
    homework_id: HomeworkId,
    request: AttachHomeworkMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: AttachMaterialToHomeworkUseCaseDep,
) -> HomeworkAttachmentResponse:
    entry = await use_case(tutor_id, homework_id, request.material_id)
    return HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)


@attachment_router.get("/attachments", response_model_exclude_none=True)
async def get_homework_attachments(
    homework_id: HomeworkId,
    claims: CurrentClaims,
    use_case: GetHomeworkAttachmentsUseCaseDep,
) -> list[HomeworkAttachmentResponse]:
    return [
        HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)
        for entry in await use_case(claims, homework_id)
    ]


@attachment_router.get("/attachments/{attachment_id}/download-url")
async def get_homework_attachment_download_url(
    homework_id: HomeworkId,
    attachment_id: UUID,
    claims: CurrentClaims,
    use_case: GetHomeworkAttachmentDownloadUrlUseCaseDep,
) -> HomeworkAttachmentDownloadResponse:
    return HomeworkAttachmentDownloadResponse(
        url=await use_case(claims, homework_id, attachment_id)
    )


@attachment_router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_from_homework(
    homework_id: HomeworkId,
    attachment_id: UUID,
    tutor_id: CurrentTutorId,
    use_case: DetachFromHomeworkUseCaseDep,
) -> None:
    await use_case(tutor_id, homework_id, attachment_id)


submission_router = APIRouter(
    prefix="/homeworks/{homework_id}/submission", tags=["homework submissions"]
)


@submission_router.get("")
async def get_homework_submission(
    homework_id: HomeworkId,
    student_id: CurrentStudentId,
    use_case: GetHomeworkSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse | None:
    view = await use_case(student_id, homework_id)
    return HomeworkSubmissionResponse.of(view) if view else None


@submission_router.post("/attachments/uploads", status_code=status.HTTP_201_CREATED)
async def reserve_submission_upload(
    homework_id: HomeworkId,
    request: ReserveHomeworkUploadRequest,
    student_id: CurrentStudentId,
    use_case: ReserveSubmissionUploadUseCaseDep,
) -> HomeworkUploadResponse:
    upload = await use_case(student_id, homework_id, request.to_command())
    return HomeworkUploadResponse.model_validate(upload, from_attributes=True)


@submission_router.post("/attachments", status_code=status.HTTP_201_CREATED)
async def add_submission_attachment(
    homework_id: HomeworkId,
    request: AddSubmissionAttachmentRequest,
    student_id: CurrentStudentId,
    use_case: AddSubmissionAttachmentUseCaseDep,
) -> SubmissionAttachmentResponse:
    return SubmissionAttachmentResponse.of(
        await use_case(student_id, homework_id, request.to_command())
    )


@submission_router.get("/attachments/{attachment_id}/download-url")
async def get_submission_attachment_download_url(
    homework_id: HomeworkId,
    attachment_id: SubmissionAttachmentId,
    student_id: CurrentStudentId,
    use_case: GetSubmissionAttachmentDownloadUrlUseCaseDep,
) -> HomeworkAttachmentDownloadResponse:
    return HomeworkAttachmentDownloadResponse(
        url=await use_case(student_id, homework_id, attachment_id)
    )


@submission_router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_submission_attachment(
    homework_id: HomeworkId,
    attachment_id: SubmissionAttachmentId,
    student_id: CurrentStudentId,
    use_case: RemoveSubmissionAttachmentUseCaseDep,
) -> None:
    await use_case(student_id, homework_id, attachment_id)


@submission_router.post("/submit")
async def submit_homework(
    homework_id: HomeworkId,
    request: SubmitHomeworkRequest,
    student_id: CurrentStudentId,
    use_case: SubmitHomeworkUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(
        await use_case(student_id, homework_id, request.to_command())
    )


review_router = APIRouter(
    prefix="/homeworks/{homework_id}/submissions", tags=["homework submissions"]
)


@review_router.get("")
async def list_homework_submissions(
    homework_id: HomeworkId,
    tutor_id: CurrentTutorId,
    use_case: GetHomeworkSubmissionsUseCaseDep,
) -> list[HomeworkSubmissionEntryResponse]:
    return [
        HomeworkSubmissionEntryResponse.of(entry) for entry in await use_case(tutor_id, homework_id)
    ]


@review_router.get("/{submission_id}")
async def get_submission_for_review(
    homework_id: HomeworkId,
    submission_id: HomeworkSubmissionId,
    tutor_id: CurrentTutorId,
    use_case: GetReviewableSubmissionUseCaseDep,
) -> HomeworkSubmissionResponse:
    return HomeworkSubmissionResponse.of(await use_case(tutor_id, homework_id, submission_id))


@review_router.put("/{submission_id}/grade")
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


@review_router.get("/{submission_id}/attachments/{attachment_id}/download-url")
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
