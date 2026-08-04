from typing import Annotated, Final

from fastapi import Cookie, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_session
from lumen.core.errors import AuthenticationError
from lumen.identity.application.usecases.auth import (
    LoginUserUseCase,
    OAuthLoginUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from lumen.identity.application.usecases.users import (
    ChangePasswordUseCase,
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    ReactivateUserUseCase,
    UpdateUserUseCase,
)
from lumen.identity.domain.interfaces.repositories import (
    IOAuthConnectionRepository,
    ITutorProfileRepository,
    IUserRepository,
)
from lumen.identity.domain.interfaces.security import (
    IPasswordHasher,
    ITokenEncryptor,
    ITokenService,
)
from lumen.identity.infrastructure.db.repositories import (
    SqlAlchemyOAuthConnectionRepository,
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.identity.infrastructure.security import (
    AuthCookieManager,
    BcryptPasswordHasher,
    FernetTokenEncryptor,
    GoogleOAuthClient,
    PyJWTService,
)
from lumen.shared.domain.ids import UserId

BEARER_PREFIX: Final = "Bearer "

SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_user_repository(session: SessionDep) -> IUserRepository:
    return SqlAlchemyUserRepository(session)


def get_tutor_profile_repository(session: SessionDep) -> ITutorProfileRepository:
    return SqlAlchemyTutorProfileRepository(session)


def get_token_encryptor(settings: SettingsDep) -> ITokenEncryptor:
    return FernetTokenEncryptor(settings.oauth_token_encryption_key.get_secret_value())


def get_oauth_connection_repository(
    session: SessionDep,
    encryptor: Annotated[ITokenEncryptor, Depends(get_token_encryptor)],
) -> IOAuthConnectionRepository:
    return SqlAlchemyOAuthConnectionRepository(session, encryptor)


def get_google_oauth_client(request: Request) -> GoogleOAuthClient:
    return GoogleOAuthClient(request.app.state.oauth)


def get_password_hasher() -> IPasswordHasher:
    return BcryptPasswordHasher()


def get_token_service(settings: SettingsDep) -> ITokenService:
    return PyJWTService(
        secret=settings.jwt_secret.get_secret_value(),
        access_expiration=settings.access_token_expiration,
        refresh_expiration=settings.refresh_token_expiration,
    )


def get_cookie_manager(settings: SettingsDep) -> AuthCookieManager:
    return AuthCookieManager(
        access_token_max_age=settings.cookie_access_token_max_age,
        refresh_token_max_age=settings.cookie_refresh_token_max_age,
        secure=settings.cookie_secure,
    )


UserRepositoryDep = Annotated[IUserRepository, Depends(get_user_repository)]
TutorProfileRepositoryDep = Annotated[
    ITutorProfileRepository, Depends(get_tutor_profile_repository)
]
OAuthConnectionRepositoryDep = Annotated[
    IOAuthConnectionRepository, Depends(get_oauth_connection_repository)
]
GoogleOAuthClientDep = Annotated[GoogleOAuthClient, Depends(get_google_oauth_client)]
PasswordHasherDep = Annotated[IPasswordHasher, Depends(get_password_hasher)]
TokenServiceDep = Annotated[ITokenService, Depends(get_token_service)]
CookieManagerDep = Annotated[AuthCookieManager, Depends(get_cookie_manager)]


def get_access_token(
    authorization: Annotated[str | None, Header()] = None,
    access_token: Annotated[str | None, Cookie()] = None,
) -> str:
    if authorization and authorization.startswith(BEARER_PREFIX):
        return authorization.removeprefix(BEARER_PREFIX)
    if access_token:
        return access_token
    raise AuthenticationError("Authentication required")


def get_current_user_id(
    token: Annotated[str, Depends(get_access_token)], token_service: TokenServiceDep
) -> UserId:
    return token_service.decode_access_token(token).user_id


CurrentUserId = Annotated[UserId, Depends(get_current_user_id)]


def get_register_user_use_case(
    user_repo: UserRepositoryDep,
    tutor_profile_repo: TutorProfileRepositoryDep,
    password_hasher: PasswordHasherDep,
) -> RegisterUserUseCase:
    return RegisterUserUseCase(user_repo, tutor_profile_repo, password_hasher)


def get_login_use_case(
    user_repo: UserRepositoryDep,
    password_hasher: PasswordHasherDep,
    token_service: TokenServiceDep,
) -> LoginUserUseCase:
    return LoginUserUseCase(user_repo, password_hasher, token_service)


def get_refresh_token_use_case(
    user_repo: UserRepositoryDep, token_service: TokenServiceDep
) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(user_repo, token_service)


def get_oauth_login_use_case(
    user_repo: UserRepositoryDep,
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    tutor_profile_repo: TutorProfileRepositoryDep,
    token_service: TokenServiceDep,
) -> OAuthLoginUseCase:
    return OAuthLoginUseCase(user_repo, oauth_connection_repo, tutor_profile_repo, token_service)


def get_change_password_use_case(
    user_repo: UserRepositoryDep, password_hasher: PasswordHasherDep
) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(user_repo, password_hasher)


def get_current_user_use_case(user_repo: UserRepositoryDep) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(user_repo)


def get_update_user_use_case(user_repo: UserRepositoryDep) -> UpdateUserUseCase:
    return UpdateUserUseCase(user_repo)


def get_deactivate_user_use_case(user_repo: UserRepositoryDep) -> DeactivateUserUseCase:
    return DeactivateUserUseCase(user_repo)


def get_reactivate_user_use_case(user_repo: UserRepositoryDep) -> ReactivateUserUseCase:
    return ReactivateUserUseCase(user_repo)
