import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.usecases.users import GetCurrentUserUseCase


@pytest.fixture
def use_case(user_repo) -> GetCurrentUserUseCase:
    return GetCurrentUserUseCase(user_repo)


class TestGetCurrentUser:
    async def test_returns_the_user(self, use_case, user_repo, user):
        assert await use_case.execute(user.id) is user
        user_repo.get_by_id.assert_awaited_once_with(user.id)

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match=str(user.id)):
            await use_case.execute(user.id)

    async def test_returns_a_deactivated_user_too(self, use_case, user):
        user.deactivate()

        assert await use_case.execute(user.id) is user
