from collections.abc import Mapping
from functools import lru_cache
from typing import Annotated

from fastapi import Cookie, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.config import Settings, get_settings
from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailRenderer
from lumen.core.email.deps import EmailSenderDep
from lumen.core.errors import AccessDeniedError, AuthenticationError
from lumen.core.google import GoogleClient
from lumen.core.google.deps import GoogleClientDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.ratelimit.deps import get_client_ip
from lumen.core.storage import PresignedUpload
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.core.zoom.deps import ZoomClientDep
from lumen.identity.application.dto.auth import (
    LoginCommand,
    RefreshTokenCommand,
    RegisterUserCommand,
    RequestPasswordResetCommand,
    ResetPasswordCommand,
    TokenPair,
)
from lumen.identity.application.dto.avatar import (
    ConfirmAvatarUploadCommand,
    ReserveAvatarUploadCommand,
)
from lumen.identity.application.dto.integration import IntegrationStatus
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.application.dto.user import (
    ChangePasswordCommand,
    UpdateUserCommand,
    UserProfile,
)
from lumen.identity.application.integrations import IntegrationCatalog
from lumen.identity.application.provider_token import (
    ProviderTokenRefresher,
    ProviderTokenRevoker,
)
from lumen.identity.application.templates import TEMPLATES
from lumen.identity.application.usecases.auth import (
    GetProviderAccessTokenUseCase,
    LoginUserUseCase,
    OAuthLoginUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
    RequestPasswordResetUseCase,
    ResetPasswordUseCase,
)
from lumen.identity.application.usecases.integrations import (
    DisableIntegrationPermissionUseCase,
    LinkProviderAccountUseCase,
    ListIntegrationsUseCase,
)
from lumen.identity.application.usecases.users import (
    ChangePasswordUseCase,
    ConfirmAvatarUploadUseCase,
    DeactivateUserUseCase,
    DeleteAvatarUseCase,
    GetCurrentUserUseCase,
    GetTutorProfileUseCase,
    GetUserProfileUseCase,
    ReactivateUserUseCase,
    ReserveAvatarUploadUseCase,
    UpdateUserUseCase,
)
from lumen.identity.domain.entities import TutorProfile, User
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider, Role
from lumen.identity.domain.interfaces.repositories import (
    OAuthConnectionRepository,
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.domain.interfaces.security import (
    AccessClaims,
    PasswordHasher,
    TokenEncryptor,
    TokenService,
)
from lumen.identity.infrastructure.db.repositories import (
    SqlAlchemyOAuthConnectionRepository,
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.identity.infrastructure.security import (
    Argon2PasswordHasher,
    AuthCookieManager,
    FernetTokenEncryptor,
    GoogleOAuthClient,
    OAuthConsentClient,
    OAuthTokenRefresher,
    PyJWTService,
    ZoomOAuthClient,
)
from lumen.shared.domain.ids import UserId

BEARER_PREFIX = "Bearer "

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


def get_access_token(
    authorization: Annotated[str | None, Header()] = None,
    access_token: Annotated[str | None, Cookie()] = None,
) -> str:
    if authorization and authorization.startswith(BEARER_PREFIX):
        return authorization.removeprefix(BEARER_PREFIX)
    if access_token:
        return access_token
    raise AuthenticationError("Authentication required")


def get_current_claims(
    token: Annotated[str, Depends(get_access_token)], token_service: TokenServiceDep
) -> AccessClaims:
    return token_service.decode_access_token(token)


CurrentClaims = Annotated[AccessClaims, Depends(get_current_claims)]


def get_current_user_id(claims: CurrentClaims) -> UserId:
    return claims.user_id


def get_current_tutor_id(claims: CurrentClaims) -> UserId:
    if claims.role is not Role.TUTOR:
        raise AccessDeniedError("Tutor role required")
    return claims.user_id


def get_current_student_id(claims: CurrentClaims) -> UserId:
    if claims.role is not Role.STUDENT:
        raise AccessDeniedError("Student role required")
    return claims.user_id


def user_rate_limit_key(request: Request) -> str:
    try:
        token = get_access_token(
            request.headers.get("authorization"), request.cookies.get("access_token")
        )
        claims = get_token_service(get_settings()).decode_access_token(token)
    except AuthenticationError:
        return get_client_ip(request)
    return f"user:{claims.user_id}"


CurrentUserId = Annotated[UserId, Depends(get_current_user_id)]
CurrentTutorId = Annotated[UserId, Depends(get_current_tutor_id)]
CurrentStudentId = Annotated[UserId, Depends(get_current_student_id)]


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
) -> OAuthLoginUseCase:
    return OAuthLoginUseCase(
        uow,
        user_repo,
        oauth_connection_repo,
        tutor_profile_repo,
        token_service,
        storage,
        google,
    )


OAuthLoginUseCaseDep = Annotated[
    UseCase[[OAuthUserInfo, Role | None], TokenPair],
    Depends(get_oauth_login_use_case),
]


def get_link_provider_account_use_case(
    uow: UowDep, oauth_connection_repo: OAuthConnectionRepositoryDep, outbox: OutboxDep
) -> LinkProviderAccountUseCase:
    return LinkProviderAccountUseCase(uow, oauth_connection_repo, outbox)


LinkProviderAccountUseCaseDep = Annotated[
    UseCase[[UserId, OAuthUserInfo, str], None],
    Depends(get_link_provider_account_use_case),
]


def get_change_password_use_case(
    uow: UowDep, user_repo: UserRepositoryDep, password_hasher: PasswordHasherDep
) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(uow, user_repo, password_hasher)


ChangePasswordUseCaseDep = Annotated[
    UseCase[[UserId, ChangePasswordCommand], None],
    Depends(get_change_password_use_case),
]


@lru_cache
def get_email_renderer() -> EmailRenderer:
    return EmailRenderer(TEMPLATES)


def get_request_password_reset_use_case(
    user_repo: UserRepositoryDep,
    token_service: TokenServiceDep,
    email_sender: EmailSenderDep,
    email_renderer: Annotated[EmailRenderer, Depends(get_email_renderer)],
    settings: SettingsDep,
) -> RequestPasswordResetUseCase:
    return RequestPasswordResetUseCase(
        user_repo,
        token_service,
        email_sender,
        email_renderer,
        settings.frontend_url,
        settings.password_reset_token_expiration,
    )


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


def get_integration_catalog(settings: SettingsDep) -> IntegrationCatalog:
    return IntegrationCatalog.build_integration_catalog(settings)


IntegrationCatalogDep = Annotated[IntegrationCatalog, Depends(get_integration_catalog)]


def get_token_refreshers(
    google: GoogleClientDep, zoom: ZoomClientDep
) -> Mapping[OAuthProvider, ProviderTokenRefresher]:
    return {
        OAuthProvider.GOOGLE: OAuthTokenRefresher(google),
        OAuthProvider.ZOOM: OAuthTokenRefresher(zoom),
    }


TokenRefreshersDep = Annotated[
    Mapping[OAuthProvider, ProviderTokenRefresher], Depends(get_token_refreshers)
]


def get_google_access_token_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    token_refreshers: TokenRefreshersDep,
    catalog: IntegrationCatalogDep,
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo,
        token_refreshers[OAuthProvider.GOOGLE],
        OAuthProvider.GOOGLE,
        catalog.get(OAuthProvider.GOOGLE).scopes_of(IntegrationPermission.MEET),
    )


GetGoogleAccessTokenUseCaseDep = Annotated[
    UseCase[[UserId], str | None],
    Depends(get_google_access_token_use_case),
]


def get_zoom_access_token_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    token_refreshers: TokenRefreshersDep,
    catalog: IntegrationCatalogDep,
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo,
        token_refreshers[OAuthProvider.ZOOM],
        OAuthProvider.ZOOM,
        catalog.get(OAuthProvider.ZOOM).scopes_of(IntegrationPermission.ZOOM_MEETING),
    )


GetZoomAccessTokenUseCaseDep = Annotated[
    UseCase[[UserId], str | None],
    Depends(get_zoom_access_token_use_case),
]


def get_google_calendar_token_use_case(
    oauth_connection_repo: OAuthConnectionRepository,
    google: GoogleClient,
    catalog: IntegrationCatalog,
) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo,
        OAuthTokenRefresher(google),
        OAuthProvider.GOOGLE,
        catalog.get(OAuthProvider.GOOGLE).scopes_of(IntegrationPermission.CALENDAR),
    )


def get_consent_clients(
    google: GoogleOAuthClientDep, zoom: ZoomOAuthClientDep
) -> Mapping[OAuthProvider, OAuthConsentClient]:
    return {OAuthProvider.GOOGLE: google, OAuthProvider.ZOOM: zoom}


ConsentClientsDep = Annotated[
    Mapping[OAuthProvider, OAuthConsentClient], Depends(get_consent_clients)
]


def get_token_revokers(
    google: GoogleClientDep, zoom: ZoomClientDep
) -> Mapping[OAuthProvider, ProviderTokenRevoker]:
    return {OAuthProvider.GOOGLE: google, OAuthProvider.ZOOM: zoom}


TokenRevokersDep = Annotated[
    Mapping[OAuthProvider, ProviderTokenRevoker], Depends(get_token_revokers)
]


def get_list_integrations_use_case(
    oauth_connection_repo: OAuthConnectionRepositoryDep, catalog: IntegrationCatalogDep
) -> ListIntegrationsUseCase:
    return ListIntegrationsUseCase(oauth_connection_repo, catalog)


ListIntegrationsUseCaseDep = Annotated[
    UseCase[[UserId], list[IntegrationStatus]],
    Depends(get_list_integrations_use_case),
]


def get_disable_integration_permission_use_case(
    uow: UowDep,
    oauth_connection_repo: OAuthConnectionRepositoryDep,
    catalog: IntegrationCatalogDep,
    token_revokers: TokenRevokersDep,
    outbox: OutboxDep,
) -> DisableIntegrationPermissionUseCase:
    return DisableIntegrationPermissionUseCase(
        uow, oauth_connection_repo, catalog, token_revokers, outbox
    )


DisableIntegrationPermissionUseCaseDep = Annotated[
    UseCase[[UserId, OAuthProvider, IntegrationPermission], None],
    Depends(get_disable_integration_permission_use_case),
]
