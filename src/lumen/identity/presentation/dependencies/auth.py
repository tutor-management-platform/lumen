from functools import lru_cache
from typing import Annotated

from fastapi import Depends

from lumen.core.deps import UowDep
from lumen.core.email import EmailRenderer
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.identity.application.auth import (
    LoginCommand,
    LoginUserUseCase,
    RefreshTokenCommand,
    RefreshTokenUseCase,
    RegisterUserCommand,
    RegisterUserUseCase,
    TokenPair,
)
from lumen.identity.application.oauth import OAuthLoginUseCase, OAuthUserInfo
from lumen.identity.application.password_reset import (
    TEMPLATES,
    RequestPasswordResetCommand,
    RequestPasswordResetUseCase,
    ResetPasswordCommand,
    ResetPasswordUseCase,
)
from lumen.identity.domain.user import Role, User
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


RegisterUserUseCaseDep = Annotated[
    UseCase[[RegisterUserCommand], User],
    Depends(get_register_user_use_case),
]


def get_login_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> LoginUserUseCase:
    return LoginUserUseCase(uow, user_repo, password_hasher, token_service)


LoginUseCaseDep = Annotated[
    UseCase[[LoginCommand], TokenPair],
    Depends(get_login_use_case),
]


def get_refresh_token_use_case(
    user_repo: UserRepositoryDep, token_service: TokenServiceDep
) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(user_repo, token_service)


RefreshTokenUseCaseDep = Annotated[
    UseCase[[RefreshTokenCommand], TokenPair],
    Depends(get_refresh_token_use_case),
]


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


OAuthLoginUseCaseDep = Annotated[
    UseCase[[OAuthUserInfo, Role | None], TokenPair],
    Depends(get_oauth_login_use_case),
]


@lru_cache
def get_email_renderer() -> EmailRenderer:
    return EmailRenderer(TEMPLATES)


def get_request_password_reset_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, outbox: OutboxDep
) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(uow, user_repo, outbox)


RequestPasswordResetUseCaseDep = Annotated[
    UseCase[[RequestPasswordResetCommand], None],
    Depends(get_request_password_reset_use_case),
]


def get_reset_password_use_case(
    uow: UowDep,
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> ResetPasswordUseCase:
    return ResetPasswordUseCase(uow, user_repo, password_hasher, token_service)


ResetPasswordUseCaseDep = Annotated[
    UseCase[[ResetPasswordCommand], None],
    Depends(get_reset_password_use_case),
]
