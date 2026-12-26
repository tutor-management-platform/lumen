from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.email import EmailRenderer
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.storage.deps import FileStorageDep
from lumen.identity.application.auth import (
    LoginUserUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from lumen.identity.application.oauth import OAuthLoginUseCase
from lumen.identity.application.password_reset import (
    TEMPLATES,
    RequestPasswordResetUseCase,
    ResetPasswordUseCase,
)
from lumen.identity.presentation.dependencies.adapters import (
    OAuthConnectionRepositoryDep,
    PasswordHasherDep,
    TokenServiceDep,
    TutorProfileRepositoryDep,
    UserRepositoryDep,
)


def get_register_user_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    tutor_profile_repo: TutorProfileRepositoryDep,
    password_hasher: PasswordHasherDep,
) -> RegisterUserUseCase:
    return RegisterUserUseCase(uow, user_repo, tutor_profile_repo, password_hasher)


RegisterUserUseCaseDep = Annotated[RegisterUserUseCase, Depends(get_register_user_use_case)]


def get_login_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> LoginUserUseCase:
    return LoginUserUseCase(uow, user_repo, password_hasher, token_service)


LoginUserUseCaseDep = Annotated[LoginUserUseCase, Depends(get_login_use_case)]


def get_refresh_token_use_case(
    user_repo: UserRepositoryDep, token_service: TokenServiceDep
) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(user_repo, token_service)


RefreshTokenUseCaseDep = Annotated[RefreshTokenUseCase, Depends(get_refresh_token_use_case)]


def get_oauth_login_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    tutor_profile_repo: TutorProfileRepositoryDep,
    token_service: TokenServiceDep,
    storage: FileStorageDep,
    google: GoogleClientDep,
    outbox: OutboxDep,
) -> OAuthLoginUseCase:
    return OAuthLoginUseCase(
        uow,
        user_repo,
        oauth_connection_repo,
        tutor_profile_repo,
        token_service,
        storage,
        google,
        outbox,
    )


OAuthLoginUseCaseDep = Annotated[OAuthLoginUseCase, Depends(get_oauth_login_use_case)]


@lru_cache
def get_email_renderer() -> EmailRenderer:
    return EmailRenderer(TEMPLATES)


def get_request_password_reset_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, outbox: OutboxDep
) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(uow, user_repo, outbox)


RequestPasswordResetUseCaseDep = Annotated[
    RequestPasswordResetUseCase, Depends(get_request_password_reset_use_case)
]


def get_reset_password_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> ResetPasswordUseCase:
    return ResetPasswordUseCase(uow, user_repo, password_hasher, token_service)


ResetPasswordUseCaseDep = Annotated[ResetPasswordUseCase, Depends(get_reset_password_use_case)]
