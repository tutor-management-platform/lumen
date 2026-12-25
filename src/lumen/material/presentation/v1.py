from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.presentation.api import CurrentTutorId
from lumen.material.presentation.dependencies import (
    CreateMaterialCategoryUseCaseDep,
    CreateMaterialUseCaseDep,
    DeleteMaterialCategoryUseCaseDep,
    DeleteMaterialUseCaseDep,
    GetMaterialCategoriesUseCaseDep,
    GetMaterialCategoryUseCaseDep,
    GetMaterialDownloadUrlUseCaseDep,
    GetMaterialsUseCaseDep,
    GetMaterialUseCaseDep,
    UpdateMaterialCategoryUseCaseDep,
    UpdateMaterialUseCaseDep,
)
from lumen.material.presentation.schemas import (
    CreateMaterialCategoryRequest,
    CreateMaterialRequest,
    MaterialCategoryResponse,
    MaterialDownloadResponse,
    MaterialResponse,
    MaterialSummaryResponse,
    MaterialUploadResponse,
    UpdateMaterialCategoryRequest,
    UpdateMaterialRequest,
)
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId

materials_router = APIRouter(prefix="/materials", tags=["materials"])


@materials_router.post("", status_code=status.HTTP_201_CREATED)
async def create_material(
    request: CreateMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateMaterialUseCaseDep,
) -> MaterialUploadResponse:
    return MaterialUploadResponse.of(await use_case(tutor_id, request.to_command()))


@materials_router.get("")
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


@materials_router.get("/{material_id}")
async def get_material(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialUseCaseDep,
) -> MaterialResponse:
    return MaterialResponse.model_validate(await use_case(tutor_id, material_id))


@materials_router.get("/{material_id}/download-url")
async def get_material_download_url(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialDownloadUrlUseCaseDep,
) -> MaterialDownloadResponse:
    return MaterialDownloadResponse(url=await use_case(tutor_id, material_id))


@materials_router.patch("/{material_id}")
async def update_material(
    material_id: MaterialId,
    request: UpdateMaterialRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateMaterialUseCaseDep,
) -> MaterialResponse:
    material = await use_case(tutor_id, material_id, request.to_command())
    return MaterialResponse.model_validate(material)


@materials_router.delete("/{material_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material(
    material_id: MaterialId,
    tutor_id: CurrentTutorId,
    use_case: DeleteMaterialUseCaseDep,
) -> Response:
    await use_case(tutor_id, material_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


categories_router = APIRouter(prefix="/material-categories", tags=["material categories"])


@categories_router.post("", status_code=status.HTTP_201_CREATED)
async def create_material_category(
    request: CreateMaterialCategoryRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    category = await use_case(tutor_id, request.to_command())
    return MaterialCategoryResponse.model_validate(category)


@categories_router.get("")
async def get_material_categories(
    tutor_id: CurrentTutorId,
    use_case: GetMaterialCategoriesUseCaseDep,
) -> list[MaterialCategoryResponse]:
    categories = await use_case(tutor_id)
    return [MaterialCategoryResponse.model_validate(category) for category in categories]


@categories_router.get("/{category_id}")
async def get_material_category(
    category_id: MaterialCategoryId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    return MaterialCategoryResponse.model_validate(await use_case(tutor_id, category_id))


@categories_router.patch("/{category_id}")
async def update_material_category(
    category_id: MaterialCategoryId,
    request: UpdateMaterialCategoryRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    category = await use_case(tutor_id, category_id, request.to_command())
    return MaterialCategoryResponse.model_validate(category)


@categories_router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material_category(
    category_id: MaterialCategoryId,
    tutor_id: CurrentTutorId,
    use_case: DeleteMaterialCategoryUseCaseDep,
) -> None:
    await use_case(tutor_id, category_id)


router = APIRouter()
router.include_router(materials_router)
router.include_router(categories_router)
