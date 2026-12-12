import logging
from collections.abc import Mapping

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ExternalServiceError
from lumen.core.outbox import Outbox
from lumen.identity.application.dto.integration import IntegrationPermissionsChanged
from lumen.identity.application.integrations import IntegrationCatalog
from lumen.identity.application.provider_token import ProviderTokenRevoker
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId

log = logging.getLogger(__name__)


class DisableIntegrationPermissionUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        oauth_connection_repo: OAuthConnectionRepository,
        catalog: IntegrationCatalog,
        token_revokers: Mapping[OAuthProvider, ProviderTokenRevoker],
        outbox: Outbox,
    ) -> None:
        self.uow = uow
        self.oauth_connection_repo = oauth_connection_repo
        self.catalog = catalog
        self.token_revokers = token_revokers
        self.outbox = outbox

    async def __call__(
        self, user_id: UserId, provider: OAuthProvider, permission: IntegrationPermission
    ) -> None:
        integration = self.catalog.get(provider)
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, provider)
        if connection is None or not integration.is_enabled(connection, permission):
            return

        connection.drop_scopes(integration.scopes_of(permission))
        if not integration.enabled_permissions(connection):
            await self._revoke(connection)
            connection.clear_tokens()

        await self.oauth_connection_repo.update(connection)
        await self.outbox.enqueue(user_id, IntegrationPermissionsChanged(provider=provider))
        await self.uow.commit()

    async def _revoke(self, connection: OAuthConnection) -> None:
        token = connection.refresh_token or connection.access_token
        if token is None:
            return
        try:
            await self.token_revokers[connection.provider].revoke_token(token)
        except ExternalServiceError as error:
            log.warning(
                "Could not revoke the %s grant of user %s: %s",
                connection.provider,
                connection.user_id,
                error,
            )
