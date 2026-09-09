from fastapi import APIRouter, Response, status

from lumen.identity.presentation.api import CurrentTutorId
from lumen.material.presentation.api.dependencies import (
    CreateMaterialCategoryUseCaseDep,
    DeleteMaterialCategoryUseCaseDep,
    GetMaterialCategoriesUseCaseDep,
    GetMaterialCategoryUseCaseDep,
    UpdateMaterialCategoryUseCaseDep,
)
from lumen.material.presentation.api.schemas.material_category import (
    CreateMaterialCategoryRequest,
    MaterialCategoryResponse,
    UpdateMaterialCategoryRequest,
)
from lumen.shared.domain.ids import MaterialCategoryId

router = APIRouter(prefix="/material-categories", tags=["material categories"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_material_category(
    request: CreateMaterialCategoryRequest,
    tutor_id: CurrentTutorId,
    use_case: CreateMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    category = await use_case(tutor_id, request.to_command())
    return MaterialCategoryResponse.model_validate(category)


@router.get("")
async def get_material_categories(
    tutor_id: CurrentTutorId,
    use_case: GetMaterialCategoriesUseCaseDep,
) -> list[MaterialCategoryResponse]:
    categories = await use_case(tutor_id)
    return [MaterialCategoryResponse.model_validate(category) for category in categories]


@router.get("/{category_id}")
async def get_material_category(
    category_id: MaterialCategoryId,
    tutor_id: CurrentTutorId,
    use_case: GetMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    return MaterialCategoryResponse.model_validate(await use_case(tutor_id, category_id))


@router.patch("/{category_id}")
async def update_material_category(
    category_id: MaterialCategoryId,
    request: UpdateMaterialCategoryRequest,
    tutor_id: CurrentTutorId,
    use_case: UpdateMaterialCategoryUseCaseDep,
) -> MaterialCategoryResponse:
    category = await use_case(tutor_id, category_id, request.to_command())
    return MaterialCategoryResponse.model_validate(category)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_material_category(
    category_id: MaterialCategoryId,
    tutor_id: CurrentTutorId,
    use_case: DeleteMaterialCategoryUseCaseDep,
) -> Response:
    await use_case(tutor_id, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
