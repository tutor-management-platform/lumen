import pytest

from lumen.identity.application.dto.auth import LoginCommand
from lumen.identity.application.usecases.auth import LoginUserUseCase
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import InvalidCredentialsError, UserDeactivatedError


@pytest.fixture
def use_case(user_repo, password_hasher, token_service) -> LoginUserUseCase:
    return LoginUserUseCase(user_repo, password_hasher, token_service)


@pytest.fixture
def command() -> LoginCommand:
    return LoginCommand(email="tutor@lumen.io", password="s3cret-password")


class TestLoginUser:
    async def test_returns_both_tokens(self, use_case, command, user_repo, user):
        user_repo.get_by_email.return_value = user

        tokens = await use_case.execute(command)

        assert tokens.access_token == "access-token"
        assert tokens.refresh_token == "refresh-token"

    async def test_signs_the_token_for_the_user_found(
        self, use_case, command, user_repo, token_service, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case.execute(command)

        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    async def test_records_the_login(self, use_case, command, user_repo, user):
        user_repo.get_by_email.return_value = user

        await use_case.execute(command)

        assert user_repo.save.await_args.args[0].last_login_at is not None

    async def test_rejects_an_unknown_email(self, use_case, command, user_repo):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_rejects_a_wrong_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        user_repo.get_by_email.return_value = user
        password_hasher.verify.return_value = False

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_rejects_an_account_without_a_password(
        self, use_case, command, user_repo, make_user
    ):
        user_repo.get_by_email.return_value = make_user(password_hash=None)

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_hides_whether_the_account_exists_or_uses_social_login(
        self, use_case, command, user_repo, make_user
    ):
        user_repo.get_by_email.return_value = None
        with pytest.raises(InvalidCredentialsError) as unknown:
            await use_case.execute(command)

        user_repo.get_by_email.return_value = make_user(password_hash=None)
        with pytest.raises(InvalidCredentialsError) as social:
            await use_case.execute(command)

        assert str(unknown.value) == str(social.value)

    async def test_spends_a_verification_even_when_no_user_matches_to_level_the_timing(
        self, use_case, command, user_repo, password_hasher
    ):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

        password_hasher.spend_verify_time.assert_called_once_with("s3cret-password")

    async def test_rejects_a_deactivated_account(self, use_case, command, user_repo, user):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case.execute(command)

    async def test_issues_no_tokens_when_the_login_fails(
        self, use_case, command, user_repo, token_service
    ):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

        token_service.create_access_token.assert_not_called()
