import logging
from datetime import timedelta

from lumen.core.errors import InvalidGrantError
from lumen.identity.application.provider_token import ProviderTokenRefresher
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

log = logging.getLogger(__name__)


class GetGoogleAccessTokenUseCase:
    def __init__(
        self,
        oauth_connection_repo: OAuthConnectionRepository,
        token_refresher: ProviderTokenRefresher,
        required_scopes: tuple[str, ...],
    ) -> None:
        self.oauth_connection_repo = oauth_connection_repo
        self.token_refresher = token_refresher
        self.required_scopes = required_scopes

    async def __call__(self, user_id: UserId) -> str | None:
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, OAuthProvider.GOOGLE)
        if connection is None or not connection.has_scopes(self.required_scopes):
            return None

        expires_at = connection.token_expires_at
        if connection.access_token and expires_at and expires_at > utcnow() + timedelta(minutes=1):
            return connection.access_token

        if connection.refresh_token is None:
            return None

        try:
            token = await self.token_refresher.refresh(connection.refresh_token)
        except InvalidGrantError:
            log.warning("Google no longer accepts the grant of user %s, forgetting it", user_id)
            connection.clear_tokens()
            await self.oauth_connection_repo.update(connection)
            return None

        connection.renew_tokens(
            token.access_token, token.refresh_token, token.expires_at, token.scope
        )
        await self.oauth_connection_repo.update(connection)
        return token.access_token
