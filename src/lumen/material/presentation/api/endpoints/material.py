from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.material.presentation.api.dependencies import (
    CreateMaterialUseCaseDep,
    DeleteMaterialUseCaseDep,
    GetMaterialDownloadUrlUseCaseDep,
    GetMaterialsUseCaseDep,
    GetMaterialUseCaseDep,
    UpdateMaterialUseCaseDep,
)
from lumen.material.presentation.api.schemas.material import (
    CreateMaterialRequest,
    MaterialDownloadResponse,
    MaterialResponse,
    MaterialSummaryResponse,
    MaterialUploadResponse,
    UpdateMaterialRequest,
)
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId

router = APIRouter(prefix="/materials", tags=["materials"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_material(
    request: CreateMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateMaterialUseCaseDep,
) -> MaterialUploadResponse:
    return MaterialUploadResponse.of(await use_case(tutor_id, request.to_command()))


@router.get("")
async def get_materials(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: GetMaterialsUseCaseDep,
    category_id: Annotated[MaterialCategoryId | None, Query(alias="categoryId")] = None,
) -> PageResponse[MaterialSummaryResponse]:
    page = await use_case(tutor_id, category_id, page_request)
    return PageResponse.of(
        [MaterialSummaryResponse.model_validate(item) for item in page.content],
        page_request,
        page.total_elements,
    )


@router.get("/{material_id}")
async def get_material(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialUseCaseDep,
) -> MaterialResponse:
    return MaterialResponse.model_validate(await use_case(tutor_id, material_id))


@router.get("/{material_id}/download-url")
async def get_material_download_url(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialDownloadUrlUseCaseDep,
) -> MaterialDownloadResponse:
    return MaterialDownloadResponse(url=await use_case(tutor_id, material_id))


@router.patch("/{material_id}")
async def update_material(
    material_id: MaterialId,
    request: UpdateMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateMaterialUseCaseDep,
) -> MaterialResponse:
    material = await use_case(tutor_id, material_id, request.to_command())
    return MaterialResponse.model_validate(material)


@router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: DeleteMaterialUseCaseDep,
) -> Response:
    await use_case(tutor_id, material_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
