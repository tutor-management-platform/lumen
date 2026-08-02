from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from lumen.identity.application.dto.user import UpdateUserCommand
from lumen.identity.application.usecases.users import (
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    ReactivateUserUseCase,
    UpdateUserUseCase,
)
from lumen.identity.presentation.api.dependencies import (
    CurrentUserId,
    get_current_user_use_case,
    get_deactivate_user_use_case,
    get_reactivate_user_use_case,
    get_update_user_use_case,
)
from lumen.identity.presentation.api.schemas.user import UserResponse, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_me(
    user_id: CurrentUserId,
    use_case: Annotated[GetCurrentUserUseCase, Depends(get_current_user_use_case)],
) -> UserResponse:
    return UserResponse.model_validate(await use_case.execute(user_id))


@router.put("/me")
async def update_me(
    request: UserUpdateRequest,
    user_id: CurrentUserId,
    use_case: Annotated[UpdateUserUseCase, Depends(get_update_user_use_case)],
) -> UserResponse:
    user = await use_case.execute(user_id, UpdateUserCommand(**request.model_dump()))
    return UserResponse.model_validate(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_me(
    user_id: CurrentUserId,
    use_case: Annotated[DeactivateUserUseCase, Depends(get_deactivate_user_use_case)],
) -> Response:
    await use_case.execute(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/me/reactivate", status_code=status.HTTP_204_NO_CONTENT)
async def reactivate_me(
    user_id: CurrentUserId,
    use_case: Annotated[ReactivateUserUseCase, Depends(get_reactivate_user_use_case)],
) -> Response:
    await use_case.execute(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
