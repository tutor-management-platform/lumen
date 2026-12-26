from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.identity.infrastructure.oauth import OAuthTokenRefresher
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import ExternalServiceError, InvalidGrantError

REFRESH_TOKEN = "stored-refresh"
SCOPE = "user:read:user meeting:write:meeting"


@pytest.fixture
def provider() -> AsyncMock:
    client = AsyncMock(spec=GoogleClient)
    client.service = "Google"
    client.refresh_access_token.return_value = {
        "access_token": "fresh-access",
        "expires_in": 3599,
        "scope": SCOPE,
        "token_type": "bearer",
    }
    return client


@pytest.fixture
def refresher(provider) -> OAuthTokenRefresher:
    return OAuthTokenRefresher(provider)


class TestRefresh:
    # GIVEN Google answering with a new access token and its lifetime
    # WHEN the token is refreshed
    # THEN the token has the scopes and an expiry in UTC, and there is no new refresh token
    async def test_reads_the_new_token_with_an_aware_expiry_and_no_refresh_token(
        self, refresher, provider
    ):
        before = utcnow()

        token = await refresher.refresh(REFRESH_TOKEN)

        provider.refresh_access_token.assert_awaited_once_with(REFRESH_TOKEN)
        assert (token.access_token, token.scope, token.refresh_token) == (
            "fresh-access",
            SCOPE,
            None,
        )
        lifetime = timedelta(seconds=3599)
        assert before + lifetime <= token.expires_at <= utcnow() + lifetime

    # GIVEN a provider answering with a new refresh token
    # WHEN the token is refreshed
    # THEN the new refresh token is returned
    async def test_reads_a_rotated_refresh_token(self, refresher, provider):
        provider.refresh_access_token.return_value = {
            "access_token": "fresh-access",
            "refresh_token": "rotated-refresh",
            "expires_in": 3599,
        }

        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.refresh_token == "rotated-refresh"


class TestFailures:
    # GIVEN a provider answering without a token or with a wrong lifetime
    # WHEN the token is refreshed
    # THEN the error names the provider
    @pytest.mark.parametrize(
        ("client_type", "service", "body"),
        [
            (GoogleClient, "Google", {"token_type": "bearer"}),
            (GoogleClient, "Google", {"access_token": "fresh-access", "expires_in": "soon"}),
            (ZoomClient, "Zoom", {"token_type": "bearer"}),
        ],
        ids=["google-no-token", "google-bad-lifetime", "zoom-no-token"],
    )
    async def test_names_the_provider_when_the_body_is_unexpected(self, client_type, service, body):
        client = AsyncMock(spec=client_type)
        client.service = service
        client.refresh_access_token.return_value = body

        with pytest.raises(ExternalServiceError) as raised:
            await OAuthTokenRefresher(client).refresh(REFRESH_TOKEN)

        assert str(raised.value) == f"{service} token endpoint returned an unexpected body"

    # GIVEN a provider that no longer accepts the refresh token
    # WHEN the token is refreshed
    # THEN the error about the revoked grant is passed on
    async def test_lets_a_revoked_grant_through(self, refresher, provider):
        provider.refresh_access_token.side_effect = InvalidGrantError("Invalid Token!")

        with pytest.raises(InvalidGrantError):
            await refresher.refresh(REFRESH_TOKEN)
