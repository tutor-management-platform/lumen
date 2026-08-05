from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_by_id.return_value = user
    return user_repo


@pytest.fixture
def password_hasher(password_hasher) -> AsyncMock:
    password_hasher.hash.return_value = "new-hash"
    return password_hasher
