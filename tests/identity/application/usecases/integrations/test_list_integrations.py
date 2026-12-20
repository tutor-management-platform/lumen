import pytest

from lumen.identity.application.dto.integration import IntegrationStatus, PermissionStatus
from lumen.identity.application.usecases.integrations import ListIntegrationsUseCase
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider


@pytest.fixture
def use_case(oauth_connection_repo, catalog) -> ListIntegrationsUseCase:
    return ListIntegrationsUseCase(oauth_connection_repo, catalog)


def google(**overrides) -> IntegrationStatus:
    defaults = {
        "provider": OAuthProvider.GOOGLE,
        "connected": True,
        "account_email": "ada@gmail.com",
        "permissions": [PermissionStatus(permission=IntegrationPermission.MEET, enabled=True)],
    }
    return IntegrationStatus(**(defaults | overrides))


class TestListIntegrations:
    async def test_lists_every_provider_of_the_catalog_even_unconnected(self, use_case, user):
        assert await use_case(user.id) == [
            google(
                connected=False,
                account_email=None,
                permissions=[
                    PermissionStatus(permission=IntegrationPermission.MEET, enabled=False)
                ],
            )
        ]

    async def test_reports_a_connection_with_meet(self, use_case, connected, user):
        connected()

        assert await use_case(user.id) == [google()]

    async def test_reports_a_google_sign_in_without_meet(self, use_case, connected, user):
        connected(scope="openid email profile")

        [status] = await use_case(user.id)

        assert status.connected
        assert status.permissions == [
            PermissionStatus(permission=IntegrationPermission.MEET, enabled=False)
        ]

    async def test_keeps_the_account_linked_after_the_tokens_were_forgotten(
        self, use_case, connected, user
    ):
        connected().clear_tokens()

        [status] = await use_case(user.id)

        assert status.connected
        assert status.account_email == "ada@gmail.com"
        assert not status.permissions[0].enabled
