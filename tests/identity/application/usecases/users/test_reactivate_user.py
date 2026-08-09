import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.identity.application.usecases.users import ReactivateUserUseCase


@pytest.fixture
def use_case(uow, user_repo) -> ReactivateUserUseCase:
    return ReactivateUserUseCase(uow, user_repo)


class TestReactivateUser:
    async def test_clears_the_deactivation(self, use_case, user_repo, user):
        user.deactivate()

        await use_case.execute(user.id)

        assert user.is_active
        user_repo.update.assert_awaited_once_with(user)

    async def test_rejects_a_user_already_active(self, use_case, user_repo, user):
        with pytest.raises(InvalidStateError, match="already active"):
            await use_case.execute(user.id)

        user_repo.update.assert_not_awaited()

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id)
