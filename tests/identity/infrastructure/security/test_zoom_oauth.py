from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest
from authlib.integrations.starlette_client import OAuth
from pydantic import SecretStr

from lumen.core.errors import AuthenticationError
from lumen.core.zoom import ZoomClient
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.security import ZoomOAuthClient, register_zoom

TOKEN = {
    "access_token": "zoom-access",
    "refresh_token": "zoom-refresh",
    "expires_at": 1785000000,
    "scope": "user:read:user meeting:write:meeting",
}
ME = {"id": "KDcuGIm1QgePTO8WbOqwIQ", "email": "ada@zoom.example", "display_name": "Ada"}


@pytest.fixture
def authlib_client() -> AsyncMock:
    client = AsyncMock()
    client.authorize_access_token.return_value = TOKEN
    return client


@pytest.fixture
def oauth(authlib_client) -> Mock:
    registry = Mock(spec=OAuth)
    registry.create_client.return_value = authlib_client
    return registry


@pytest.fixture
def zoom() -> AsyncMock:
    client = AsyncMock(spec=ZoomClient)
    client.get_me.return_value = ME
    return client


@pytest.fixture
def consent(oauth, zoom) -> ZoomOAuthClient:
    return ZoomOAuthClient(oauth, zoom)


def registered(settings):
    registry = OAuth()
    register_zoom(registry, settings)
    return registry.create_client("zoom")


class TestRegistration:
    def test_authorizes_at_zoom_with_the_app_credentials(self, settings):
        client = registered(settings)

        assert client.authorize_url == "https://zoom.us/oauth/authorize"
        assert client.access_token_url == "https://zoom.us/oauth/token"
        assert client.client_id == "zoom-client-id"
        assert client.client_secret == "zoom-client-secret"

    def test_binds_the_code_to_this_browser_with_pkce(self, settings):
        assert registered(settings).client_kwargs["code_challenge_method"] == "S256"

    def test_authenticates_a_confidential_client_with_its_secret(self, settings):
        client = registered(settings)

        assert client.client_kwargs["token_endpoint_auth_method"] == "client_secret_basic"

    def test_treats_an_app_without_a_secret_as_a_public_client(self, settings):
        public = settings.model_copy(update={"zoom_client_secret": SecretStr("")})

        client = registered(public)

        assert client.client_secret is None
        assert client.client_kwargs["token_endpoint_auth_method"] == "none"


class TestStartConsent:
    async def test_uses_the_zoom_registration(self, consent, oauth):
        oauth.create_client.assert_called_once_with("zoom")

    async def test_asks_for_the_requested_scope_only(self, consent, authlib_client):
        request = Mock()

        await consent.start_consent(request, "https://api.lumen.io/callback", "user:read:user")

        authlib_client.authorize_redirect.assert_awaited_once_with(
            request, "https://api.lumen.io/callback", scope="user:read:user"
        )


class TestComplete:
    async def test_reads_the_zoom_user_with_the_new_access_token(self, consent, zoom):
        await consent.complete(Mock())

        zoom.get_me.assert_awaited_once_with("zoom-access")

    async def test_links_the_zoom_user_id_and_email(self, consent):
        info = await consent.complete(Mock())

        assert info.provider is OAuthProvider.ZOOM
        assert info.provider_user_id == "KDcuGIm1QgePTO8WbOqwIQ"
        assert info.email == "ada@zoom.example"

    async def test_carries_the_tokens_and_the_granted_scope(self, consent):
        info = await consent.complete(Mock())

        assert info.access_token == "zoom-access"
        assert info.refresh_token == "zoom-refresh"
        assert info.scope == "user:read:user meeting:write:meeting"
        assert info.token_expires_at == datetime.fromtimestamp(1785000000, UTC)

    @pytest.mark.parametrize("missing", ["id", "email"])
    async def test_refuses_a_profile_without_an_id_or_email(self, consent, zoom, missing):
        zoom.get_me.return_value = {key: value for key, value in ME.items() if key != missing}

        with pytest.raises(AuthenticationError, match="required profile attributes"):
            await consent.complete(Mock())
