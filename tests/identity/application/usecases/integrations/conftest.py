from unittest.mock import AsyncMock

import pytest

from lumen.core.outbox import Outbox
from lumen.identity.application.integrations import Integration, IntegrationCatalog
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import IntegrationPermission, OAuthProvider

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


@pytest.fixture
def catalog() -> IntegrationCatalog:
    return IntegrationCatalog(
        [
            Integration(
                provider=OAuthProvider.GOOGLE,
                sign_in_scopes=("openid", "email", "profile"),
                permissions={IntegrationPermission.MEET: (MEET_SCOPE,)},
            )
        ]
    )


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def connected(oauth_connection_repo, user):
    def store(**overrides) -> OAuthConnection:
        defaults = {
            "user_id": user.id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "provider_account_email": "ada@gmail.com",
            "access_token": "ya29.access",
            "refresh_token": "1//0e-refresh",
            "scope": f"openid email profile {MEET_SCOPE}",
        }
        connection = OAuthConnection(**(defaults | overrides))
        oauth_connection_repo.get_by_user_id.return_value = connection
        return connection

    return store
