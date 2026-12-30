import logging
from dataclasses import dataclass

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.google import GoogleClient
from lumen.core.outbox import Outbox
from lumen.core.storage import FileStorage
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.ports import TokenService
from lumen.identity.domain.exceptions import RoleRequiredError, UserDeactivatedError
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.ports import (
    OAuthConnectionRepository,
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.domain.user import AVATAR_EXTENSIONS, Role, TutorProfile, User, avatar_mime_type
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.value_objects import Email
from lumen.shared.errors import (
    ExternalServiceError,
    InvalidInputError,
    ResourceNotFoundError,
    StorageUnavailableError,
)

log = logging.getLogger(__name__)


class OAuthUserInfo(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: OAuthProvider
    provider_user_id: str = Field(min_length=1, max_length=255)
    email: Email
    full_name: str | None = Field(default=None, max_length=150)
    photo_url: str | None = Field(default=None, max_length=512)
    access_token: str | None = None
    refresh_token: str | None = None
    token_expires_at: AwareDatetime | None = None
    scope: str | None = Field(default=None, max_length=512)


class IntegrationPermissionsChanged(BaseModel):
    user_id: UserId
    provider: OAuthProvider


@dataclass(frozen=True, slots=True)
class OAuthLoginUseCase:
    uow: UnitOfWork
    user_repo: UserRepository
    oauth_connection_repo: OAuthConnectionRepository
    tutor_profile_repo: TutorProfileRepository
    token_service: TokenService
    storage: FileStorage
    google: GoogleClient
    outbox: Outbox

    async def __call__(self, info: OAuthUserInfo, role: Role | None = None) -> TokenPair:
        connection = await self.oauth_connection_repo.get_by_provider_user_id(
            info.provider, info.provider_user_id, for_update=True
        )

        if connection:
            user, created = await self._returning_user(connection, info), False
        else:
            user, created = await self._link_or_create_user(info, role)

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        user.record_login()
        await self.user_repo.record_login(user)
        await self.uow.commit()

        if created and info.photo_url is not None:
            await self._import_avatar(user, info.photo_url)

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )

    async def _returning_user(self, connection: OAuthConnection, info: OAuthUserInfo) -> User:
        connection.provider_account_email = info.email
        connection.renew_tokens(
            info.access_token, info.refresh_token, info.token_expires_at, info.scope
        )
        await self.oauth_connection_repo.update(connection)

        user = await self.user_repo.get_by_id(connection.user_id)
        if user is None:
            raise ResourceNotFoundError("User", connection.user_id)
        return user

    async def _link_or_create_user(
        self, info: OAuthUserInfo, role: Role | None
    ) -> tuple[User, bool]:
        user = await self.user_repo.get_by_email(info.email)
        created = user is None
        earlier = None
        if user is None:
            if role is None:
                raise RoleRequiredError("Choose a role to create the account")
            user = await self._create_user(info, role)
        else:
            earlier = await self.oauth_connection_repo.get_by_user_id(
                user.id, info.provider, for_update=True
            )
            user = await self._revoke_credentials(user.id)

        connection = OAuthConnection(
            user_id=user.id,
            provider=info.provider,
            provider_user_id=info.provider_user_id,
            provider_account_email=info.email,
            access_token=info.access_token,
            refresh_token=info.refresh_token,
            token_expires_at=info.token_expires_at,
            scope=info.scope,
        )
        if earlier is None:
            await self.oauth_connection_repo.create(connection)
        else:
            connection.id = earlier.id
            await self.oauth_connection_repo.update(connection)
            await self.outbox.enqueue(
                connection.id,
                IntegrationPermissionsChanged(user_id=user.id, provider=info.provider),
            )
        return user, created

    async def _revoke_credentials(self, user_id: UserId) -> User:
        user = await self.user_repo.get_for_update(user_id)
        if user is None:
            raise ResourceNotFoundError("User", user_id)
        user.revoke_credentials()
        await self.user_repo.update(user)
        return user

    async def _create_user(self, info: OAuthUserInfo, role: Role) -> User:
        user = User(
            email=info.email,
            password_hash=None,
            full_name=info.full_name or info.email,
            role=role,
        )
        await self.user_repo.create(user)
        if role is Role.TUTOR:
            await self.tutor_profile_repo.create(TutorProfile(user_id=user.id))
        return user

    async def _import_avatar(self, user: User, photo_url: str) -> None:
        try:
            data, content_type = await self.google.download_photo(photo_url)
            mime_type = avatar_mime_type(content_type, len(data))
            key = await self.storage.put_object(
                user.avatar_prefix, f"avatar{AVATAR_EXTENSIONS[mime_type]}", mime_type, data
            )
        except (ExternalServiceError, InvalidInputError, StorageUnavailableError) as error:
            log.warning("Could not import the provider photo for user %s: %s", user.id, error)
            return

        saved = await self.user_repo.get_for_update(user.id)
        if saved is None:
            return
        saved.change_avatar(key)
        await self.user_repo.update(saved)
        await self.uow.commit()
