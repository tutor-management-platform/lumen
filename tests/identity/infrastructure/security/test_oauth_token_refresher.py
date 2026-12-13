from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.identity.infrastructure.security import OAuthTokenRefresher
from lumen.shared.domain.mixins import utcnow

REFRESH_TOKEN = "stored-refresh"
SCOPE = "user:read:user meeting:write:meeting"


@pytest.fixture(params=[(GoogleClient, "Google"), (ZoomClient, "Zoom")], ids=["google", "zoom"])
def client(request) -> AsyncMock:
    client_type, service = request.param
    client = AsyncMock(spec=client_type)
    client.service = service
    client.refresh_access_token.return_value = {
        "access_token": "fresh-access",
        "expires_in": 3599,
        "scope": SCOPE,
        "token_type": "bearer",
    }
    return client


@pytest.fixture
def refresher(client) -> OAuthTokenRefresher:
    return OAuthTokenRefresher(client)


class TestRefresh:
    async def test_refreshes_with_the_stored_refresh_token(self, refresher, client):
        await refresher.refresh(REFRESH_TOKEN)

        client.refresh_access_token.assert_awaited_once_with(REFRESH_TOKEN)

    async def test_reads_the_new_access_token_and_scope(self, refresher):
        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.access_token == "fresh-access"
        assert token.scope == SCOPE

    async def test_reads_no_refresh_token_when_the_provider_keeps_the_old_one(self, refresher):
        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.refresh_token is None

    async def test_reads_a_rotated_refresh_token(self, refresher, client):
        client.refresh_access_token.return_value = {
            "access_token": "fresh-access",
            "refresh_token": "rotated-refresh",
            "expires_in": 3599,
        }

        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.refresh_token == "rotated-refresh"

    async def test_turns_the_lifetime_into_an_aware_expiry(self, refresher):
        before = utcnow()

        token = await refresher.refresh(REFRESH_TOKEN)

        lifetime = timedelta(seconds=3599)
        assert before + lifetime <= token.expires_at <= utcnow() + lifetime


class TestFailures:
    @pytest.mark.parametrize(
        "body",
        [{"token_type": "bearer"}, {"access_token": "fresh-access", "expires_in": "soon"}],
        ids=["no-token", "bad-lifetime"],
    )
    async def test_names_the_provider_when_the_body_is_unexpected(self, refresher, client, body):
        client.refresh_access_token.return_value = body

        with pytest.raises(ExternalServiceError) as raised:
            await refresher.refresh(REFRESH_TOKEN)

        assert str(raised.value) == f"{client.service} token endpoint returned an unexpected body"

    async def test_lets_a_provider_failure_through(self, refresher, client):
        client.refresh_access_token.side_effect = ExternalServiceError("answered 400")

        with pytest.raises(ExternalServiceError, match="answered 400"):
            await refresher.refresh(REFRESH_TOKEN)

    async def test_lets_a_revoked_grant_through(self, refresher, client):
        client.refresh_access_token.side_effect = InvalidGrantError("Invalid Token!")

        with pytest.raises(InvalidGrantError):
            await refresher.refresh(REFRESH_TOKEN)
