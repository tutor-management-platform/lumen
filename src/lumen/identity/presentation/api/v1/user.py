from fastapi import APIRouter, status

from lumen.identity.application.dto.user import UpdateUserCommand
from lumen.identity.domain.entities import User
from lumen.identity.presentation.api.dependencies import (
    CurrentUserId,
    CurrentUserUseCaseDep,
    DeactivateUserUseCaseDep,
    ReactivateUserUseCaseDep,
    UpdateUserUseCaseDep,
)
from lumen.identity.presentation.api.schemas.user import UserResponse, UserUpdateRequest

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_me(
    user_id: CurrentUserId,
    use_case: CurrentUserUseCaseDep,
) -> UserResponse:
    return UserResponse.model_validate(await use_case(user_id))


@router.put("/me")
async def update_me(
    request: UserUpdateRequest,
    user_id: CurrentUserId,
    use_case: UpdateUserUseCaseDep,
) -> UserResponse:
    user: User = await use_case(user_id, UpdateUserCommand(**request.model_dump()))
    return UserResponse.model_validate(user)


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_me(
    user_id: CurrentUserId,
    use_case: DeactivateUserUseCaseDep,
) -> None:
    await use_case(user_id)


@router.post("/me/reactivate", status_code=status.HTTP_204_NO_CONTENT)
async def reactivate_me(
    user_id: CurrentUserId,
    use_case: ReactivateUserUseCaseDep,
) -> None:
    await use_case(user_id)
