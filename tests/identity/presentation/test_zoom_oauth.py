from datetime import UTC, datetime
from unittest.mock import AsyncMock, Mock

import pytest
from authlib.integrations.starlette_client import OAuth
from pydantic import SecretStr

from lumen.core.zoom import ZoomClient
from lumen.identity.application.oauth import OAuthUserInfo
from lumen.identity.domain.oauth import OAuthProvider
from lumen.identity.presentation.zoom_oauth import ZoomOAuthClient, register_zoom
from lumen.shared.errors import AuthenticationError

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
    # GIVEN the settings of the application
    # WHEN Zoom is registered as a provider
    # THEN the consent opens at Zoom with the id and the secret of the app
    def test_authorizes_at_zoom_with_the_app_credentials(self, settings):
        client = registered(settings)

        assert client.authorize_url == "https://zoom.us/oauth/authorize"
        assert client.access_token_url == "https://zoom.us/oauth/token"
        assert client.client_id == "zoom-client-id"
        assert client.client_secret == "zoom-client-secret"

    # GIVEN the settings of the application
    # WHEN Zoom is registered as a provider
    # THEN the consent is protected with PKCE
    def test_binds_the_code_to_this_browser_with_pkce(self, settings):
        assert registered(settings).client_kwargs["code_challenge_method"] == "S256"

    # GIVEN a Zoom app with a secret
    # WHEN Zoom is registered as a provider
    # THEN the app proves itself with the secret in the header
    def test_authenticates_a_confidential_client_with_its_secret(self, settings):
        client = registered(settings)

        assert client.client_kwargs["token_endpoint_auth_method"] == "client_secret_basic"

    # GIVEN a Zoom app without a secret
    # WHEN Zoom is registered as a provider
    # THEN it is a public client that sends no secret
    def test_treats_an_app_without_a_secret_as_a_public_client(self, settings):
        public = settings.model_copy(update={"zoom_client_secret": SecretStr("")})

        client = registered(public)

        assert client.client_secret is None
        assert client.client_kwargs["token_endpoint_auth_method"] == "none"


class TestStartConsent:
    # GIVEN a requested scope
    # WHEN the consent is started
    # THEN Zoom is asked for exactly this scope
    async def test_asks_for_the_requested_scope_only(self, consent, authlib_client):
        request = Mock()

        await consent.start_consent(request, "https://api.lumen.io/callback", "user:read:user")

        authlib_client.authorize_redirect.assert_awaited_once_with(
            request, "https://api.lumen.io/callback", scope="user:read:user"
        )


class TestComplete:
    # GIVEN Zoom returning the user to the app after the consent
    # WHEN the consent is completed
    # THEN the profile is read with the new token, and the account and the tokens are returned
    async def test_links_the_zoom_user_read_with_the_new_access_token(self, consent, zoom):
        info = await consent.complete(Mock())

        zoom.get_me.assert_awaited_once_with("zoom-access")
        assert info == OAuthUserInfo(
            provider=OAuthProvider.ZOOM,
            provider_user_id="KDcuGIm1QgePTO8WbOqwIQ",
            email="ada@zoom.example",
            access_token="zoom-access",
            refresh_token="zoom-refresh",
            token_expires_at=datetime.fromtimestamp(1785000000, UTC),
            scope="user:read:user meeting:write:meeting",
        )

    # GIVEN a Zoom profile without an id or an address
    # WHEN the consent is completed
    # THEN it is refused because a part of the profile is missing
    @pytest.mark.parametrize("missing", ["id", "email"])
    async def test_refuses_a_profile_without_an_id_or_email(self, consent, zoom, missing):
        zoom.get_me.return_value = {key: value for key, value in ME.items() if key != missing}

        with pytest.raises(AuthenticationError, match="required profile attributes"):
            await consent.complete(Mock())
