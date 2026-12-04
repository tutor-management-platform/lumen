from uuid import UUID

from fastapi import APIRouter, status

from lumen.identity.presentation.api import CurrentTutorId
from lumen.identity.presentation.api.dependencies import CurrentClaims
from lumen.shared.domain.ids import HomeworkId
from lumen.workspace.presentation.api.dependencies import (
    AttachMaterialToHomeworkUseCaseDep,
    AttachToHomeworkUseCaseDep,
    DetachFromHomeworkUseCaseDep,
    GetHomeworkAttachmentDownloadUrlUseCaseDep,
    GetHomeworkAttachmentsUseCaseDep,
    ReserveHomeworkUploadUseCaseDep,
)
from lumen.workspace.presentation.api.schemas.homework_attachment import (
    AttachHomeworkMaterialRequest,
    AttachToHomeworkRequest,
    HomeworkAttachmentDownloadResponse,
    HomeworkAttachmentResponse,
    HomeworkUploadResponse,
    ReserveHomeworkUploadRequest,
)

router = APIRouter(prefix="/homeworks/{homework_id}", tags=["homework attachments"])


@router.post("/attachments/uploads", status_code=status.HTTP_201_CREATED)
async def reserve_homework_upload(
    homework_id: HomeworkId,
    request: ReserveHomeworkUploadRequest,
    tutor_id: CurrentTutorId,
    use_case: ReserveHomeworkUploadUseCaseDep,
) -> HomeworkUploadResponse:
    upload = await use_case(tutor_id, homework_id, request.to_command())
    return HomeworkUploadResponse.model_validate(upload, from_attributes=True)


@router.post("/attachments", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True)
async def attach_to_homework(
    homework_id: HomeworkId,
    request: AttachToHomeworkRequest,
    tutor_id: CurrentTutorId,
    use_case: AttachToHomeworkUseCaseDep,
) -> HomeworkAttachmentResponse:
    entry = await use_case(tutor_id, homework_id, request.to_command())
    return HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)


@router.post("/materials", status_code=status.HTTP_201_CREATED, response_model_exclude_none=True)
async def attach_material_to_homework(
    homework_id: HomeworkId,
    request: AttachHomeworkMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: AttachMaterialToHomeworkUseCaseDep,
) -> HomeworkAttachmentResponse:
    entry = await use_case(tutor_id, homework_id, request.material_id)
    return HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)


@router.get("/attachments", response_model_exclude_none=True)
async def get_homework_attachments(
    homework_id: HomeworkId,
    claims: CurrentClaims,
    use_case: GetHomeworkAttachmentsUseCaseDep,
) -> list[HomeworkAttachmentResponse]:
    return [
        HomeworkAttachmentResponse.model_validate(entry, from_attributes=True)
        for entry in await use_case(claims, homework_id)
    ]


@router.get("/attachments/{attachment_id}/download-url")
async def get_homework_attachment_download_url(
    homework_id: HomeworkId,
    attachment_id: UUID,
    claims: CurrentClaims,
    use_case: GetHomeworkAttachmentDownloadUrlUseCaseDep,
) -> HomeworkAttachmentDownloadResponse:
    return HomeworkAttachmentDownloadResponse(
        url=await use_case(claims, homework_id, attachment_id)
    )


@router.delete("/attachments/{attachment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def detach_from_homework(
    homework_id: HomeworkId,
    attachment_id: UUID,
    tutor_id: CurrentTutorId,
    use_case: DetachFromHomeworkUseCaseDep,
) -> None:
    await use_case(tutor_id, homework_id, attachment_id)
