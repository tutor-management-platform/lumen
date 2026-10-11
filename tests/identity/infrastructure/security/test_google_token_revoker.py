from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.identity.infrastructure.security import GoogleTokenRevoker

REFRESH_TOKEN = "1//0e-refresh"


@pytest.fixture
def google() -> AsyncMock:
    return AsyncMock(spec=GoogleClient)


class TestRevoke:
    async def test_revokes_the_token_at_google(self, google):
        await GoogleTokenRevoker(google).revoke(REFRESH_TOKEN)

        google.revoke_token.assert_awaited_once_with(REFRESH_TOKEN)

    async def test_lets_a_google_failure_through(self, google):
        google.revoke_token.side_effect = ExternalServiceError("answered 503")

        with pytest.raises(ExternalServiceError):
            await GoogleTokenRevoker(google).revoke(REFRESH_TOKEN)
