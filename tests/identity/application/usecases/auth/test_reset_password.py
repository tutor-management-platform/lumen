import logging
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.errors import AuthenticationError, InvalidInputError
from lumen.identity.application.dto.auth import ResetPasswordCommand
from lumen.identity.application.usecases.auth import ResetPasswordUseCase
from lumen.identity.domain.exceptions import InvalidResetTokenError, TokenExpiredError
from lumen.identity.domain.interfaces.security import PasswordResetClaims


@pytest.fixture
def token_service(token_service, user) -> Mock:
    token_service.decode_password_reset_token.return_value = PasswordResetClaims(
        user_id=user.id, token_version=0
    )
    return token_service


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_for_update.return_value = user
    return user_repo


@pytest.fixture
def use_case(uow, user_repo, password_hasher, token_service) -> ResetPasswordUseCase:
    return ResetPasswordUseCase(uow, user_repo, password_hasher, token_service)


@pytest.fixture
def command() -> ResetPasswordCommand:
    return ResetPasswordCommand(token="reset-token", new_password="n3w-password")


class TestResetPassword:
    async def test_stores_the_hash_of_the_new_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        password_hasher.hash.return_value = "new-hash"

        await use_case(command)

        password_hasher.hash.assert_awaited_once_with("n3w-password")
        user_repo.update.assert_awaited_once_with(user)
        assert user.password_hash == "new-hash"

    async def test_bumps_the_token_version(self, use_case, command, user):
        await use_case(command)

        assert user.token_version == 1

    async def test_gives_a_google_only_account_a_password(
        self, use_case, command, user_repo, make_user, password_hasher
    ):
        google_user = make_user(password_hash=None)
        user_repo.get_for_update.return_value = google_user
        password_hasher.hash.return_value = "new-hash"

        await use_case(command)

        assert google_user.password_hash == "new-hash"

    async def test_commits(self, use_case, command, uow):
        await use_case(command)

        uow.commit.assert_awaited_once()

    async def test_locks_the_user_named_by_the_token(
        self, use_case, command, token_service, user_repo, user
    ):
        await use_case(command)

        token_service.decode_password_reset_token.assert_called_once_with("reset-token")
        user_repo.get_for_update.assert_awaited_once_with(user.id)

    async def test_logs_the_reset_without_the_token(self, use_case, command, user, caplog):
        with caplog.at_level(logging.INFO):
            await use_case(command)

        assert str(user.id) in caplog.text
        assert "reset-token" not in caplog.text

    @pytest.mark.parametrize(
        "error", [AuthenticationError("Invalid token"), TokenExpiredError("Token has expired")]
    )
    async def test_rejects_a_token_the_service_refuses(
        self, use_case, command, token_service, user_repo, error
    ):
        token_service.decode_password_reset_token.side_effect = error

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

        user_repo.get_for_update.assert_not_awaited()

    async def test_rejects_a_link_already_used(self, use_case, command, user):
        user.reset_password("earlier-hash")

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

    async def test_rejects_a_link_of_a_deleted_user(self, use_case, command, user_repo):
        user_repo.get_for_update.return_value = None

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

    async def test_rejects_a_link_of_a_deactivated_user(self, use_case, command, user):
        user.deactivate()

        with pytest.raises(InvalidResetTokenError, match="invalid or has expired"):
            await use_case(command)

    async def test_changes_nothing_when_the_link_is_rejected(
        self, use_case, command, user, user_repo, password_hasher, uow
    ):
        user.reset_password("earlier-hash")

        with pytest.raises(InvalidResetTokenError):
            await use_case(command)

        password_hasher.hash.assert_not_awaited()
        user_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_reports_a_bad_link_as_bad_input_not_as_a_lost_session(
        self, use_case, command, token_service
    ):
        token_service.decode_password_reset_token.side_effect = TokenExpiredError("expired")

        with pytest.raises(InvalidInputError) as raised:
            await use_case(command)

        assert not isinstance(raised.value, AuthenticationError)

    @pytest.mark.parametrize("password", ["short", "x" * 129])
    def test_rejects_a_password_outside_the_allowed_length(self, password):
        with pytest.raises(ValueError, match="new_password"):
            ResetPasswordCommand(token="reset-token", new_password=password)

    def test_rejects_an_empty_token(self):
        with pytest.raises(ValueError, match="token"):
            ResetPasswordCommand(token="", new_password="n3w-password")
