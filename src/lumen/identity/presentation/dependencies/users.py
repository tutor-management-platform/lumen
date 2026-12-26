from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.storage import PresignedUpload
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.avatars import (
    ConfirmAvatarUploadCommand,
    ConfirmAvatarUploadUseCase,
    DeleteAvatarUseCase,
    ReserveAvatarUploadCommand,
    ReserveAvatarUploadUseCase,
)
from lumen.identity.application.users import (
    ChangePasswordCommand,
    ChangePasswordUseCase,
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    GetTutorProfileUseCase,
    GetUserProfileUseCase,
    ReactivateUserUseCase,
    UpdateUserCommand,
    UpdateUserUseCase,
    UserProfile,
)
from lumen.identity.domain.user import TutorProfile, User
from lumen.identity.presentation.dependencies.adapters import (
    PasswordHasherDep,
    TokenServiceDep,
    TutorProfileRepositoryDep,
    UserRepositoryDep,
)
from lumen.shared.domain.ids import UserId


def get_change_password_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(uow, user_repo, password_hasher, token_service)


ChangePasswordUseCaseDep = Annotated[
    UseCase[[UserId, ChangePasswordCommand], TokenPair],
    Depends(get_change_password_use_case),
]


def get_current_user_use_case(user_repo: UserRepositoryDep) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(user_repo)


CurrentUserUseCaseDep = Annotated[
    UseCase[[UserId], User],
    Depends(get_current_user_use_case),
]


def get_tutor_profile_use_case(
    profile_repo: TutorProfileRepositoryDep,
) -> GetTutorProfileUseCase:
    return GetTutorProfileUseCase(profile_repo)


TutorProfileUseCaseDep = Annotated[
    UseCase[[UserId], TutorProfile | None],
    Depends(get_tutor_profile_use_case),
]


def get_user_profile_use_case(
    get_current_user: CurrentUserUseCaseDep, storage: FileStorageDep
) -> GetUserProfileUseCase:
    return GetUserProfileUseCase(get_current_user, storage)


UserProfileUseCaseDep = Annotated[
    UseCase[[UserId], UserProfile],
    Depends(get_user_profile_use_case),
]


def get_update_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, get_user_profile: UserProfileUseCaseDep
) -> UpdateUserUseCase:
    return UpdateUserUseCase(uow, user_repo, get_user_profile)


UpdateUserUseCaseDep = Annotated[
    UseCase[[UserId, UpdateUserCommand], UserProfile],
    Depends(get_update_user_use_case),
]


def get_reserve_avatar_upload_use_case(
    user_repo: UserRepositoryDep, storage: FileStorageDep
) -> ReserveAvatarUploadUseCase:
    return ReserveAvatarUploadUseCase(user_repo, storage)


ReserveAvatarUploadUseCaseDep = Annotated[
    UseCase[[UserId, ReserveAvatarUploadCommand], PresignedUpload],
    Depends(get_reserve_avatar_upload_use_case),
]


def get_confirm_avatar_upload_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    storage: FileStorageDep,
    get_user_profile: UserProfileUseCaseDep,
) -> ConfirmAvatarUploadUseCase:
    return ConfirmAvatarUploadUseCase(uow, user_repo, storage, get_user_profile)


ConfirmAvatarUploadUseCaseDep = Annotated[
    UseCase[[UserId, ConfirmAvatarUploadCommand], UserProfile],
    Depends(get_confirm_avatar_upload_use_case),
]


def get_delete_avatar_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, storage: FileStorageDep
) -> DeleteAvatarUseCase:
    return DeleteAvatarUseCase(uow, user_repo, storage)


DeleteAvatarUseCaseDep = Annotated[
    UseCase[[UserId], None],
    Depends(get_delete_avatar_use_case),
]


def get_deactivate_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep
) -> DeactivateUserUseCase:
    return DeactivateUserUseCase(uow, user_repo)


DeactivateUserUseCaseDep = Annotated[
    UseCase[[UserId], None],
    Depends(get_deactivate_user_use_case),
]


def get_reactivate_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep
) -> ReactivateUserUseCase:
    return ReactivateUserUseCase(uow, user_repo)


ReactivateUserUseCaseDep = Annotated[
    UseCase[[UserId], None],
    Depends(get_reactivate_user_use_case),
]
