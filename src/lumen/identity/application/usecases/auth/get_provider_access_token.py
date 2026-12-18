import logging
from datetime import timedelta
from typing import TypeGuard

from lumen.core.errors import InvalidGrantError
from lumen.identity.application.provider_token import ProviderTokenRefresher
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

log = logging.getLogger(__name__)


class GetProviderAccessTokenUseCase:
    def __init__(
        self,
        oauth_connection_repo: OAuthConnectionRepository,
        token_refresher: ProviderTokenRefresher,
        provider: OAuthProvider,
        required_scopes: tuple[str, ...],
    ) -> None:
        self.oauth_connection_repo = oauth_connection_repo
        self.token_refresher = token_refresher
        self.provider = provider
        self.required_scopes = required_scopes

    async def __call__(self, user_id: UserId) -> str | None:
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, self.provider)
        if not self._grants_access(connection):
            return None
        if _is_live(connection):
            return connection.access_token

        connection = await self.oauth_connection_repo.get_by_user_id(
            user_id, self.provider, for_update=True
        )
        if not self._grants_access(connection):
            return None
        if _is_live(connection):
            return connection.access_token
        if connection.refresh_token is None:
            return None

        try:
            token = await self.token_refresher.refresh(connection.refresh_token)
        except InvalidGrantError:
            log.warning(
                "%s no longer accepts the grant of user %s, forgetting it", self.provider, user_id
            )
            connection.clear_tokens()
            await self.oauth_connection_repo.update(connection)
            return None

        connection.renew_tokens(
            token.access_token, token.refresh_token, token.expires_at, token.scope
        )
        await self.oauth_connection_repo.update(connection)
        return token.access_token

    def _grants_access(self, connection: OAuthConnection | None) -> TypeGuard[OAuthConnection]:
        return connection is not None and connection.has_scopes(self.required_scopes)


def _is_live(connection: OAuthConnection) -> bool:
    expires_at = connection.token_expires_at
    return bool(
        connection.access_token and expires_at and expires_at > utcnow() + timedelta(minutes=1)
    )
