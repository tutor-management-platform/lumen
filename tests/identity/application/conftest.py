from unittest.mock import AsyncMock, Mock

import pytest

from lumen.identity.domain.interfaces.repositories import (
    ITutorProfileRepository,
    IUserRepository,
)
from lumen.identity.domain.interfaces.security import IPasswordHasher, ITokenService


@pytest.fixture
def user_repo() -> AsyncMock:
    return AsyncMock(spec=IUserRepository)


@pytest.fixture
def tutor_profile_repo() -> AsyncMock:
    return AsyncMock(spec=ITutorProfileRepository)


@pytest.fixture
def password_hasher() -> Mock:
    hasher = Mock(spec=IPasswordHasher)
    hasher.hash.return_value = "hashed"
    hasher.verify.return_value = True
    return hasher


@pytest.fixture
def token_service() -> Mock:
    service = Mock(spec=ITokenService)
    service.create_access_token.return_value = "access-token"
    service.create_refresh_token.return_value = "refresh-token"
    return service
