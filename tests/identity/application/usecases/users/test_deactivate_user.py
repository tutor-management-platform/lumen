import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.identity.application.usecases.users import DeactivateUserUseCase


@pytest.fixture
def use_case(uow, user_repo) -> DeactivateUserUseCase:
    return DeactivateUserUseCase(uow, user_repo)


class TestDeactivateUser:
    async def test_marks_the_user_deactivated(self, use_case, user_repo, user):
        await use_case.execute(user.id)

        assert not user.is_active
        user_repo.update.assert_awaited_once_with(user)

    async def test_rejects_a_user_already_deactivated(self, use_case, user_repo, user):
        user.deactivate()

        with pytest.raises(InvalidStateError, match="already deactivated"):
            await use_case.execute(user.id)

        user_repo.update.assert_not_awaited()

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id)
