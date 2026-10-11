from lumen.identity.application.dto.integration import IntegrationStatus, PermissionStatus
from lumen.identity.application.integrations import Integration, IntegrationCatalog
from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository
from lumen.shared.domain.ids import UserId


class ListIntegrationsUseCase:
    def __init__(
        self, oauth_connection_repo: OAuthConnectionRepository, catalog: IntegrationCatalog
    ) -> None:
        self.oauth_connection_repo = oauth_connection_repo
        self.catalog = catalog

    async def __call__(self, user_id: UserId) -> list[IntegrationStatus]:
        return [await self._status(user_id, integration) for integration in self.catalog]

    async def _status(self, user_id: UserId, integration: Integration) -> IntegrationStatus:
        connection = await self.oauth_connection_repo.get_by_user_id(user_id, integration.provider)
        return IntegrationStatus(
            provider=integration.provider,
            connected=connection is not None,
            account_email=connection.provider_account_email if connection else None,
            permissions=[
                PermissionStatus(
                    permission=permission, enabled=integration.is_enabled(connection, permission)
                )
                for permission in integration.permissions
            ],
        )
