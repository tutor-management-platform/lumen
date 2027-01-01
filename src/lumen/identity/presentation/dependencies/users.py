from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.storage.deps import FileStorageDep
from lumen.identity.application.avatars import (
    ConfirmAvatarUploadUseCase,
    DeleteAvatarUseCase,
    ReserveAvatarUploadUseCase,
)
from lumen.identity.application.users import (
    ChangePasswordUseCase,
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    GetTutorProfileUseCase,
    GetUserProfileUseCase,
    GetUserSummariesUseCase,
    GetUserSummaryByEmailUseCase,
    GetUserSummaryUseCase,
    ReactivateUserUseCase,
    UpdateUserUseCase,
)
from lumen.identity.presentation.dependencies.adapters import (
    PasswordHasherDep,
    TokenServiceDep,
    TutorProfileRepositoryDep,
    UserRepositoryDep,
)


def get_change_password_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(uow, user_repo, password_hasher, token_service)


ChangePasswordUseCaseDep = Annotated[ChangePasswordUseCase, Depends(get_change_password_use_case)]


def get_user_summary_use_case(user_repo: UserRepositoryDep) -> GetUserSummaryUseCase:
    return GetUserSummaryUseCase(user_repo)


GetUserSummaryUseCaseDep = Annotated[GetUserSummaryUseCase, Depends(get_user_summary_use_case)]


def get_user_summary_by_email_use_case(
    user_repo: UserRepositoryDep,
) -> GetUserSummaryByEmailUseCase:
    return GetUserSummaryByEmailUseCase(user_repo)


GetUserSummaryByEmailUseCaseDep = Annotated[
    GetUserSummaryByEmailUseCase, Depends(get_user_summary_by_email_use_case)
]


def get_current_user_use_case(user_repo: UserRepositoryDep) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(user_repo)


GetCurrentUserUseCaseDep = Annotated[GetCurrentUserUseCase, Depends(get_current_user_use_case)]


def get_tutor_profile_use_case(
    profile_repo: TutorProfileRepositoryDep,
) -> GetTutorProfileUseCase:
    return GetTutorProfileUseCase(profile_repo)


GetTutorProfileUseCaseDep = Annotated[GetTutorProfileUseCase, Depends(get_tutor_profile_use_case)]


def get_user_summaries_use_case(
    user_repo: UserRepositoryDep, storage: FileStorageDep
) -> GetUserSummariesUseCase:
    return GetUserSummariesUseCase(user_repo, storage)


GetUserSummariesUseCaseDep = Annotated[
    GetUserSummariesUseCase, Depends(get_user_summaries_use_case)
]


def get_user_profile_use_case(
    get_current_user: GetCurrentUserUseCaseDep, storage: FileStorageDep
) -> GetUserProfileUseCase:
    return GetUserProfileUseCase(get_current_user, storage)


GetUserProfileUseCaseDep = Annotated[GetUserProfileUseCase, Depends(get_user_profile_use_case)]


def get_update_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, get_user_profile: GetUserProfileUseCaseDep
) -> UpdateUserUseCase:
    return UpdateUserUseCase(uow, user_repo, get_user_profile)


UpdateUserUseCaseDep = Annotated[UpdateUserUseCase, Depends(get_update_user_use_case)]


def get_reserve_avatar_upload_use_case(
    user_repo: UserRepositoryDep, storage: FileStorageDep
) -> ReserveAvatarUploadUseCase:
    return ReserveAvatarUploadUseCase(user_repo, storage)


ReserveAvatarUploadUseCaseDep = Annotated[
    ReserveAvatarUploadUseCase, Depends(get_reserve_avatar_upload_use_case)
]


def get_confirm_avatar_upload_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    storage: FileStorageDep,
    outbox: OutboxDep,
    get_user_profile: GetUserProfileUseCaseDep,
) -> ConfirmAvatarUploadUseCase:
    return ConfirmAvatarUploadUseCase(uow, user_repo, storage, outbox, get_user_profile)


ConfirmAvatarUploadUseCaseDep = Annotated[
    ConfirmAvatarUploadUseCase, Depends(get_confirm_avatar_upload_use_case)
]


def get_delete_avatar_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, outbox: OutboxDep
) -> DeleteAvatarUseCase:
    return DeleteAvatarUseCase(uow, user_repo, outbox)


DeleteAvatarUseCaseDep = Annotated[DeleteAvatarUseCase, Depends(get_delete_avatar_use_case)]


def get_deactivate_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep
) -> DeactivateUserUseCase:
    return DeactivateUserUseCase(uow, user_repo)


DeactivateUserUseCaseDep = Annotated[DeactivateUserUseCase, Depends(get_deactivate_user_use_case)]


def get_reactivate_user_use_case(
    uow: UowDep, user_repo: UserRepositoryDep
) -> ReactivateUserUseCase:
    return ReactivateUserUseCase(uow, user_repo)


ReactivateUserUseCaseDep = Annotated[ReactivateUserUseCase, Depends(get_reactivate_user_use_case)]
