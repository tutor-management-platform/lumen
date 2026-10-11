import pytest

from lumen.identity.application.dto.integration import IntegrationStatus, PermissionStatus
from lumen.identity.application.usecases.integrations import ListIntegrationsUseCase
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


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

    async def test_reads_only_the_callers_own_connection(
        self, use_case, oauth_connection_repo, user
    ):
        await use_case(user.id)

        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(user.id, OAuthProvider.GOOGLE)

    async def test_exposes_no_token(self, use_case, connected, user):
        connected()

        [status] = await use_case(user.id)

        assert "ya29.access" not in status.model_dump_json()
        assert MEET_SCOPE not in status.model_dump_json()
