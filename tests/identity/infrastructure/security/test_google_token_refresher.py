from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.identity.infrastructure.security import GoogleTokenRefresher
from lumen.shared.domain.mixins import utcnow

MEET = "openid https://www.googleapis.com/auth/meetings.space.created"
REFRESH_TOKEN = "1//0e-refresh"


@pytest.fixture
def google() -> AsyncMock:
    client = AsyncMock(spec=GoogleClient)
    client.refresh_access_token.return_value = {
        "access_token": "ya29.fresh",
        "expires_in": 3599,
        "scope": MEET,
        "token_type": "Bearer",
    }
    return client


@pytest.fixture
def refresher(google) -> GoogleTokenRefresher:
    return GoogleTokenRefresher(google)


class TestRefresh:
    async def test_refreshes_with_the_stored_refresh_token(self, refresher, google):
        await refresher.refresh(REFRESH_TOKEN)

        google.refresh_access_token.assert_awaited_once_with(REFRESH_TOKEN)

    async def test_reads_the_new_access_token_and_scope(self, refresher):
        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.access_token == "ya29.fresh"
        assert token.scope == MEET

    async def test_reads_no_refresh_token_when_google_keeps_the_old_one(self, refresher):
        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.refresh_token is None

    async def test_reads_a_rotated_refresh_token(self, refresher, google):
        google.refresh_access_token.return_value = {
            "access_token": "ya29.fresh",
            "refresh_token": "1//0e-rotated",
            "expires_in": 3599,
        }

        token = await refresher.refresh(REFRESH_TOKEN)

        assert token.refresh_token == "1//0e-rotated"

    async def test_turns_the_lifetime_into_an_aware_expiry(self, refresher):
        before = utcnow()

        token = await refresher.refresh(REFRESH_TOKEN)

        lifetime = timedelta(seconds=3599)
        assert before + lifetime <= token.expires_at <= utcnow() + lifetime


class TestFailures:
    @pytest.mark.parametrize(
        "body",
        [{"token_type": "Bearer"}, {"access_token": "ya29.fresh", "expires_in": "soon"}],
        ids=["no-token", "bad-lifetime"],
    )
    async def test_reports_an_unexpected_body(self, refresher, google, body):
        google.refresh_access_token.return_value = body

        with pytest.raises(ExternalServiceError, match="unexpected body"):
            await refresher.refresh(REFRESH_TOKEN)

    async def test_lets_a_google_failure_through(self, refresher, google):
        google.refresh_access_token.side_effect = ExternalServiceError("Google answered 400")

        with pytest.raises(ExternalServiceError, match="Google answered 400"):
            await refresher.refresh(REFRESH_TOKEN)
