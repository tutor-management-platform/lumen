from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId


class LinkGoogleAccountUseCase:
    def __init__(self, uow: UnitOfWork, oauth_connection_repo: OAuthConnectionRepository) -> None:
        self.uow = uow
        self.oauth_connection_repo = oauth_connection_repo

    async def __call__(self, user_id: UserId, info: OAuthUserInfo) -> None:
        connection = await self.oauth_connection_repo.get_by_provider_user_id(
            info.provider, info.provider_user_id
        )
        if connection is None:
            await self._connect(user_id, info)
        elif connection.user_id != user_id:
            raise OAuthAccountConflictError("This Google account belongs to another user")
        else:
            connection.provider_account_email = info.email
            connection.update_tokens(
                info.access_token, info.refresh_token, info.token_expires_at, info.scope
            )
            await self.oauth_connection_repo.update(connection)

        await self.uow.commit()

    async def _connect(self, user_id: UserId, info: OAuthUserInfo) -> None:
        if await self.oauth_connection_repo.get_by_user_id(user_id, info.provider) is not None:
            raise OAuthAccountConflictError("Another Google account is already connected")

        await self.oauth_connection_repo.create(
            OAuthConnection(
                user_id=user_id,
                provider=info.provider,
                provider_user_id=info.provider_user_id,
                provider_account_email=info.email,
                access_token=info.access_token,
                refresh_token=info.refresh_token,
                token_expires_at=info.token_expires_at,
                scope=info.scope,
            )
        )
