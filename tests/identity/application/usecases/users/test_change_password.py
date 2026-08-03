import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.application.dto.user import ChangePasswordCommand
from lumen.identity.application.usecases.users import ChangePasswordUseCase
from lumen.identity.domain.exceptions import IncorrectPasswordError, PasswordlessAccountError


@pytest.fixture
def use_case(user_repo, password_hasher) -> ChangePasswordUseCase:
    return ChangePasswordUseCase(user_repo, password_hasher)


@pytest.fixture
def command() -> ChangePasswordCommand:
    return ChangePasswordCommand(current_password="s3cret-password", new_password="n3w-password")


class TestChangePassword:
    async def test_stores_the_hash_of_the_new_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        await use_case.execute(user.id, command)

        password_hasher.verify.assert_called_once_with("s3cret-password", "hashed")
        password_hasher.hash.assert_called_once_with("n3w-password")
        assert user.password_hash == "new-hash"
        user_repo.save.assert_awaited_once_with(user)

    async def test_revokes_the_refresh_tokens_already_issued(self, use_case, command, user):
        before = user.token_version

        await use_case.execute(user.id, command)

        assert user.token_version == before + 1

    async def test_rejects_a_wrong_current_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        password_hasher.verify.return_value = False

        with pytest.raises(IncorrectPasswordError, match="incorrect"):
            await use_case.execute(user.id, command)

        assert user.password_hash == "hashed"
        user_repo.save.assert_not_awaited()

    async def test_rejects_an_account_without_a_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        user.password_hash = None

        with pytest.raises(PasswordlessAccountError, match="OAuth"):
            await use_case.execute(user.id, command)

        password_hasher.verify.assert_not_called()
        user_repo.save.assert_not_awaited()

    async def test_rejects_an_unknown_user(self, use_case, command, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id, command)

    @pytest.mark.parametrize("new_password", ["short", "x" * 129])
    def test_rejects_a_new_password_outside_the_allowed_length(self, new_password):
        with pytest.raises(ValueError, match="new_password"):
            ChangePasswordCommand(current_password="s3cret-password", new_password=new_password)
