from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.identity.application.dto.integration import IntegrationPermissionsChanged
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId


class LinkProviderAccountUseCase:
    def __init__(
        self, uow: UnitOfWork, oauth_connection_repo: OAuthConnectionRepository, outbox: Outbox
    ) -> None:
        self.uow = uow
        self.oauth_connection_repo = oauth_connection_repo
        self.outbox = outbox

    async def __call__(self, user_id: UserId, info: OAuthUserInfo, requested_scope: str) -> None:
        connection = await self.oauth_connection_repo.get_by_provider_user_id(
            info.provider, info.provider_user_id
        )
        if connection is None:
            await self._connect(user_id, info, requested_scope)
        elif connection.user_id != user_id:
            raise OAuthAccountConflictError(f"This {info.provider} account belongs to another user")
        else:
            _grant(connection, info, requested_scope)
            await self.oauth_connection_repo.update(connection)

        await self.outbox.enqueue(user_id, IntegrationPermissionsChanged(provider=info.provider))
        await self.uow.commit()

    async def _connect(self, user_id: UserId, info: OAuthUserInfo, requested_scope: str) -> None:
        if await self.oauth_connection_repo.get_by_user_id(user_id, info.provider) is not None:
            raise OAuthAccountConflictError(f"Another {info.provider} account is already connected")

        connection = OAuthConnection(
            user_id=user_id, provider=info.provider, provider_user_id=info.provider_user_id
        )
        _grant(connection, info, requested_scope)
        await self.oauth_connection_repo.create(connection)


def _grant(connection: OAuthConnection, info: OAuthUserInfo, requested_scope: str) -> None:
    connection.provider_account_email = info.email
    connection.grant_tokens(
        info.access_token, info.refresh_token, info.token_expires_at, info.scope, requested_scope
    )
