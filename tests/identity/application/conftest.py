from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.identity.domain.interfaces.repositories import (
    OAuthConnectionRepository,
    TutorProfileRepository,
    UserRepository,
)
from lumen.identity.domain.interfaces.security import PasswordHasher, TokenService


@pytest.fixture
def user_repo() -> AsyncMock:
    return AsyncMock(spec=UserRepository)


@pytest.fixture
def tutor_profile_repo() -> AsyncMock:
    return AsyncMock(spec=TutorProfileRepository)


@pytest.fixture
def password_hasher() -> AsyncMock:
    hasher = AsyncMock(spec=PasswordHasher)
    hasher.hash.return_value = "hashed"
    hasher.verify.return_value = True
    return hasher


@pytest.fixture
def token_service() -> Mock:
    service = Mock(spec=TokenService)
    service.create_access_token.return_value = "access-token"
    service.create_refresh_token.return_value = "refresh-token"
    return service


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def oauth_connection_repo() -> AsyncMock:
    repo = AsyncMock(spec=OAuthConnectionRepository)
    repo.get_by_provider_user_id.return_value = None
    repo.get_by_user_id.return_value = None
    return repo
