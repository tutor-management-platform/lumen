from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.errors import AuthenticationError
from lumen.identity.application.dto.auth import RefreshTokenCommand, TokenPair
from lumen.identity.application.usecases.auth import RefreshTokenUseCase
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import TokenRevokedError, UserDeactivatedError
from lumen.identity.domain.interfaces.security import RefreshClaims


@pytest.fixture
def token_service(token_service, user) -> Mock:
    token_service.decode_refresh_token.return_value = RefreshClaims(
        user_id=user.id, token_version=user.token_version
    )
    return token_service


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_by_id.return_value = user
    return user_repo


@pytest.fixture
def use_case(user_repo, token_service) -> RefreshTokenUseCase:
    return RefreshTokenUseCase(user_repo, token_service)


@pytest.fixture
def command() -> RefreshTokenCommand:
    return RefreshTokenCommand(refresh_token="old-refresh-token")


class TestRefreshToken:
    async def test_signs_a_new_pair_for_the_user_in_the_token(
        self, use_case, command, user_repo, token_service, user
    ):
        tokens = await use_case(command)

        assert tokens == TokenPair(access_token="access-token", refresh_token="refresh-token")
        token_service.decode_refresh_token.assert_called_once_with("old-refresh-token")
        user_repo.get_by_id.assert_awaited_once_with(user.id)
        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )

    async def test_signs_with_the_current_token_version(
        self, use_case, command, user, token_service
    ):
        user.token_version = 3
        token_service.decode_refresh_token.return_value = RefreshClaims(
            user_id=user.id, token_version=3
        )

        await use_case(command)

        token_service.create_refresh_token.assert_called_once_with(user.id, 3)

    async def test_rejects_a_token_the_service_refuses(
        self, use_case, command, user_repo, token_service
    ):
        token_service.decode_refresh_token.side_effect = AuthenticationError("Invalid token")

        with pytest.raises(AuthenticationError):
            await use_case(command)

        user_repo.get_by_id.assert_not_awaited()

    async def test_rejects_a_token_of_a_deleted_user_without_signing(
        self, use_case, command, user_repo, token_service
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case(command)

        token_service.create_access_token.assert_not_called()
        token_service.create_refresh_token.assert_not_called()

    async def test_rejects_a_token_issued_before_the_password_was_reset(
        self, use_case, command, user, token_service
    ):
        user.reset_password("new-hash")

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case(command)

        token_service.create_refresh_token.assert_not_called()

    async def test_rejects_a_deactivated_account(self, use_case, command, user):
        user.deactivate()

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(command)
