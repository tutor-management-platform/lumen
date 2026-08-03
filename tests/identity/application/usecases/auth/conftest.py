from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def user_repo(user_repo) -> AsyncMock:
    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    return user_repo
