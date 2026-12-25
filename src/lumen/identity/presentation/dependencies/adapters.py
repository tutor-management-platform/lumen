from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.zoom.deps import ZoomClientDep
from lumen.identity.application.ports import PasswordHasher, TokenEncryptor, TokenService
from lumen.identity.domain.ports import (
    OAuthConnectionRepository,
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyOAuthConnectionRepository,
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.identity.infrastructure.security import (
    Argon2PasswordHasher,
    FernetTokenEncryptor,
    PyJWTService,
)
from lumen.identity.presentation.cookies import AuthCookieManager
from lumen.identity.presentation.google_oauth import GoogleOAuthClient
from lumen.identity.presentation.zoom_oauth import ZoomOAuthClient

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_user_repository(session: SessionDep) -> UserRepository:
    return SqlAlchemyUserRepository(session)


def get_tutor_profile_repository(session: SessionDep) -> TutorProfileRepository:
    return SqlAlchemyTutorProfileRepository(session)


def get_token_encryptor(settings: SettingsDep) -> TokenEncryptor:
    return FernetTokenEncryptor(settings.oauth_token_encryption_key.get_secret_value())


def get_oauth_connection_repository(
    session: SessionDep,
    encryptor: Annotated[TokenEncryptor, Depends(get_token_encryptor)],
) -> OAuthConnectionRepository:
    return SqlAlchemyOAuthConnectionRepository(session, encryptor)


def get_google_oauth_client(request: Request) -> GoogleOAuthClient:
    return GoogleOAuthClient(request.app.state.oauth)


def get_zoom_oauth_client(request: Request, zoom: ZoomClientDep) -> ZoomOAuthClient:
    return ZoomOAuthClient(request.app.state.oauth, zoom)


def get_password_hasher() -> PasswordHasher:
    return Argon2PasswordHasher()


def get_token_service(settings: SettingsDep) -> TokenService:
    return PyJWTService(
        secret=settings.jwt_secret.get_secret_value(),
        access_expiration=settings.access_token_expiration,
        refresh_expiration=settings.refresh_token_expiration,
        password_reset_expiration=settings.password_reset_token_expiration,
    )


def get_cookie_manager(settings: SettingsDep) -> AuthCookieManager:
    return AuthCookieManager(
        access_token_max_age=settings.cookie_access_token_max_age,
        refresh_token_max_age=settings.cookie_refresh_token_max_age,
        secure=settings.cookie_secure,
    )


UserRepositoryDep = Annotated[UserRepository, Depends(get_user_repository)]
TutorProfileRepositoryDep = Annotated[TutorProfileRepository, Depends(get_tutor_profile_repository)]
OAuthConnectionRepositoryDep = Annotated[
    OAuthConnectionRepository, Depends(get_oauth_connection_repository)
]
GoogleOAuthClientDep = Annotated[GoogleOAuthClient, Depends(get_google_oauth_client)]
ZoomOAuthClientDep = Annotated[ZoomOAuthClient, Depends(get_zoom_oauth_client)]
PasswordHasherDep = Annotated[PasswordHasher, Depends(get_password_hasher)]
TokenServiceDep = Annotated[TokenService, Depends(get_token_service)]
CookieManagerDep = Annotated[AuthCookieManager, Depends(get_cookie_manager)]
TokenEncryptorDep = Annotated[TokenEncryptor, Depends(get_token_encryptor)]
