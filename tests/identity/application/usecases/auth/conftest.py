from unittest.mock import AsyncMock

import pytest

from lumen.identity.domain.interfaces.repositories import OAuthConnectionRepository


@pytest.fixture
def user_repo(user_repo) -> AsyncMock:
    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    return user_repo


@pytest.fixture
def oauth_connection_repo() -> AsyncMock:
    repo = AsyncMock(spec=OAuthConnectionRepository)
    repo.get_by_provider_user_id.return_value = None
    repo.get_by_user_id.return_value = None
    return repo
