from fastapi import APIRouter, status

from lumen.identity.application.avatars import (
    ConfirmAvatarUploadCommand,
    ReserveAvatarUploadCommand,
)
from lumen.identity.application.users import UpdateUserCommand
from lumen.identity.presentation.dependencies.guards import CurrentUserId
from lumen.identity.presentation.dependencies.users import (
    ConfirmAvatarUploadUseCaseDep,
    DeactivateUserUseCaseDep,
    DeleteAvatarUseCaseDep,
    GetUserProfileUseCaseDep,
    ReactivateUserUseCaseDep,
    ReserveAvatarUploadUseCaseDep,
    UpdateUserUseCaseDep,
)
from lumen.identity.presentation.schemas import (
    AvatarConfirmRequest,
    AvatarUploadRequest,
    AvatarUploadResponse,
    UserResponse,
    UserUpdateRequest,
)

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me")
async def get_me(
    user_id: CurrentUserId,
    use_case: GetUserProfileUseCaseDep,
) -> UserResponse:
    return UserResponse.model_validate(await use_case(user_id))


@router.put("/me")
async def update_me(
    request: UserUpdateRequest,
    user_id: CurrentUserId,
    use_case: UpdateUserUseCaseDep,
) -> UserResponse:
    return UserResponse.model_validate(
        await use_case(user_id, UpdateUserCommand(**request.model_dump(exclude_unset=True)))
    )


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


@router.post("/me/avatar/uploads", status_code=status.HTTP_201_CREATED)
async def reserve_avatar_upload(
    request: AvatarUploadRequest,
    user_id: CurrentUserId,
    use_case: ReserveAvatarUploadUseCaseDep,
) -> AvatarUploadResponse:
    upload = await use_case(user_id, ReserveAvatarUploadCommand(**request.model_dump()))
    return AvatarUploadResponse.model_validate(upload, from_attributes=True)


@router.put("/me/avatar")
async def confirm_avatar_upload(
    request: AvatarConfirmRequest,
    user_id: CurrentUserId,
    use_case: ConfirmAvatarUploadUseCaseDep,
) -> UserResponse:
    return UserResponse.model_validate(
        await use_case(user_id, ConfirmAvatarUploadCommand(key=request.key))
    )


@router.delete("/me/avatar", status_code=status.HTTP_204_NO_CONTENT)
async def delete_avatar(
    user_id: CurrentUserId,
    use_case: DeleteAvatarUseCaseDep,
) -> None:
    await use_case(user_id)
