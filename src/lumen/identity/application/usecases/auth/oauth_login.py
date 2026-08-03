from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.auth import TokenPair
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.application.usecases.base import UseCase
from lumen.identity.domain.entities import OAuthConnection, TutorProfile, User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import UserDeactivatedError
from lumen.identity.domain.interfaces.repositories import (
    IOAuthConnectionRepository,
    ITutorProfileRepository,
    IUserRepository,
)
from lumen.identity.domain.interfaces.security import ITokenService

DEFAULT_ROLE = Role.TUTOR


class OAuthLoginUseCase(UseCase):
    def __init__(
        self,
        user_repo: IUserRepository,
        oauth_connection_repo: IOAuthConnectionRepository,
        tutor_profile_repo: ITutorProfileRepository,
        token_service: ITokenService,
    ) -> None:
        self.user_repo = user_repo
        self.oauth_connection_repo = oauth_connection_repo
        self.tutor_profile_repo = tutor_profile_repo
        self.token_service = token_service

    async def execute(self, info: OAuthUserInfo) -> TokenPair:
        connection = await self.oauth_connection_repo.get_by_provider_user_id(
            info.provider, info.provider_user_id
        )

        user = (
            await self._returning_user(connection, info)
            if connection
            else await self._link_or_create_user(info)
        )

        if not user.is_active:
            raise UserDeactivatedError("Account is deactivated")

        user.record_login()
        await self.user_repo.save(user)

        return TokenPair(
            access_token=self.token_service.create_access_token(user.id, user.email, user.role),
            refresh_token=self.token_service.create_refresh_token(user.id, user.token_version),
        )

    async def _returning_user(self, connection: OAuthConnection, info: OAuthUserInfo) -> User:
        connection.provider_account_email = info.email
        connection.update_tokens(
            info.access_token, info.refresh_token, info.token_expires_at, info.scope
        )
        await self.oauth_connection_repo.save(connection)

        user = await self.user_repo.get_by_id(connection.user_id)
        if user is None:
            raise ResourceNotFoundError("User", connection.user_id)
        return user

    async def _link_or_create_user(self, info: OAuthUserInfo) -> User:
        user = await self.user_repo.get_by_email(info.email)
        if user is None:
            user = await self._create_user(info)

        await self.oauth_connection_repo.save(
            OAuthConnection(
                user_id=user.id,
                provider=info.provider,
                provider_user_id=info.provider_user_id,
                provider_account_email=info.email,
                access_token=info.access_token,
                refresh_token=info.refresh_token,
                token_expires_at=info.token_expires_at,
                scope=info.scope,
            )
        )
        return user

    async def _create_user(self, info: OAuthUserInfo) -> User:
        user = User(
            email=info.email,
            password_hash=None,
            full_name=info.full_name or info.email,
            role=DEFAULT_ROLE,
            avatar_url=info.avatar_url,
        )
        await self.user_repo.save(user)
        await self.tutor_profile_repo.save(TutorProfile(user_id=user.id))
        return user
