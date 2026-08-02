import re
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.core.errors import AuthenticationError, ResourceAlreadyExistsError
from lumen.identity.application.dto.auth import (
    LoginCommand,
    RefreshTokenCommand,
    RegisterUserCommand,
)
from lumen.identity.application.usecases.auth import (
    LoginUserUseCase,
    RefreshTokenUseCase,
    RegisterUserUseCase,
)
from lumen.identity.domain.entities import TutorProfile, User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import (
    InvalidCredentialsError,
    TokenRevokedError,
    UserDeactivatedError,
)
from lumen.identity.domain.interfaces.repositories import (
    ITutorProfileRepository,
    IUserRepository,
)
from lumen.identity.domain.interfaces.security import (
    IPasswordHasher,
    ITokenService,
    RefreshClaims,
)


@pytest.fixture
def user_repo() -> AsyncMock:
    repo = AsyncMock(spec=IUserRepository)
    repo.exists_by_email.return_value = False
    repo.get_by_email.return_value = None
    return repo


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


def make_user(**overrides) -> User:
    defaults = {
        "email": "tutor@lumen.io",
        "password_hash": "hashed",
        "full_name": "Ada Lovelace",
        "role": Role.TUTOR,
    }
    return User(**(defaults | overrides))


class TestRegisterUser:
    @pytest.fixture
    def use_case(self, user_repo, tutor_profile_repo, password_hasher) -> RegisterUserUseCase:
        return RegisterUserUseCase(user_repo, tutor_profile_repo, password_hasher)

    @pytest.fixture
    def command(self) -> RegisterUserCommand:
        return RegisterUserCommand(
            email="tutor@lumen.io",
            password="s3cret-password",
            full_name="Ada Lovelace",
            role=Role.TUTOR,
        )

    async def test_stores_the_user(self, use_case, command, user_repo):
        await use_case.execute(command)

        saved = user_repo.save.await_args.args[0]
        assert saved.email == "tutor@lumen.io"
        assert saved.full_name == "Ada Lovelace"
        assert saved.role is Role.TUTOR

    async def test_never_stores_the_raw_password(self, use_case, command, user_repo):
        await use_case.execute(command)

        assert user_repo.save.await_args.args[0].password_hash == "hashed"

    async def test_hashes_the_password_given(self, use_case, command, password_hasher):
        await use_case.execute(command)

        password_hasher.hash.assert_called_once_with("s3cret-password")

    async def test_creates_a_profile_for_a_tutor(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        await use_case.execute(command)

        profile = tutor_profile_repo.save.await_args.args[0]
        assert isinstance(profile, TutorProfile)
        assert profile.user_id == user_repo.save.await_args.args[0].id

    async def test_creates_no_profile_for_a_student(self, use_case, command, tutor_profile_repo):
        await use_case.execute(command.model_copy(update={"role": Role.STUDENT}))

        tutor_profile_repo.save.assert_not_awaited()

    async def test_rejects_an_email_already_registered(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        user_repo.exists_by_email.return_value = True

        with pytest.raises(ResourceAlreadyExistsError, match=re.escape("tutor@lumen.io")):
            await use_case.execute(command)

        user_repo.save.assert_not_awaited()
        tutor_profile_repo.save.assert_not_awaited()

    @pytest.mark.parametrize("password", ["short", "", "x" * 129])
    def test_rejects_a_password_outside_the_allowed_length(self, password):
        with pytest.raises(ValueError, match="password"):
            RegisterUserCommand(
                email="tutor@lumen.io",
                password=password,
                full_name="Ada",
                role=Role.TUTOR,
            )


class TestLoginUser:
    @pytest.fixture
    def use_case(self, user_repo, password_hasher, token_service) -> LoginUserUseCase:
        return LoginUserUseCase(user_repo, password_hasher, token_service)

    @pytest.fixture
    def command(self) -> LoginCommand:
        return LoginCommand(email="tutor@lumen.io", password="s3cret-password")

    async def test_returns_both_tokens(self, use_case, command, user_repo):
        user_repo.get_by_email.return_value = make_user()

        tokens = await use_case.execute(command)

        assert tokens.access_token == "access-token"
        assert tokens.refresh_token == "refresh-token"

    async def test_signs_the_token_for_the_user_found(
        self, use_case, command, user_repo, token_service
    ):
        user = make_user()
        user_repo.get_by_email.return_value = user

        await use_case.execute(command)

        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    async def test_records_the_login(self, use_case, command, user_repo):
        user_repo.get_by_email.return_value = make_user()

        await use_case.execute(command)

        assert user_repo.save.await_args.args[0].last_login_at is not None

    async def test_rejects_an_unknown_email(self, use_case, command, user_repo):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_rejects_a_wrong_password(self, use_case, command, user_repo, password_hasher):
        user_repo.get_by_email.return_value = make_user()
        password_hasher.verify.return_value = False

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_rejects_an_account_without_a_password(self, use_case, command, user_repo):
        user_repo.get_by_email.return_value = make_user(password_hash=None)

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

    async def test_hides_whether_the_account_exists_or_uses_social_login(
        self, use_case, command, user_repo
    ):
        user_repo.get_by_email.return_value = None
        with pytest.raises(InvalidCredentialsError) as unknown:
            await use_case.execute(command)

        user_repo.get_by_email.return_value = make_user(password_hash=None)
        with pytest.raises(InvalidCredentialsError) as social:
            await use_case.execute(command)

        assert str(unknown.value) == str(social.value)

    async def test_hashes_even_when_no_user_matches_to_level_the_timing(
        self, use_case, command, user_repo, password_hasher
    ):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case.execute(command)

        password_hasher.hash.assert_called_once_with("s3cret-password")

    async def test_rejects_a_deactivated_account(self, use_case, command, user_repo):
        user = make_user()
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


class TestRefreshToken:
    @pytest.fixture
    def user(self) -> User:
        return make_user()

    @pytest.fixture
    def token_service(self, token_service, user) -> Mock:
        token_service.decode_refresh_token.return_value = RefreshClaims(
            user_id=user.id, token_version=user.token_version
        )
        return token_service

    @pytest.fixture
    def use_case(self, user_repo, token_service, user) -> RefreshTokenUseCase:
        user_repo.get_by_id.return_value = user
        return RefreshTokenUseCase(user_repo, token_service)

    @pytest.fixture
    def command(self) -> RefreshTokenCommand:
        return RefreshTokenCommand(refresh_token="old-refresh-token")

    async def test_returns_both_tokens(self, use_case, command):
        tokens = await use_case.execute(command)

        assert tokens.access_token == "access-token"
        assert tokens.refresh_token == "refresh-token"

    async def test_reads_the_user_named_by_the_token(
        self, use_case, command, user_repo, token_service, user
    ):
        await use_case.execute(command)

        token_service.decode_refresh_token.assert_called_once_with("old-refresh-token")
        user_repo.get_by_id.assert_awaited_once_with(user.id)

    async def test_signs_the_pair_for_the_user_found(self, use_case, command, token_service, user):
        await use_case.execute(command)

        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    async def test_leaves_the_user_untouched(self, use_case, command, user_repo):
        await use_case.execute(command)

        user_repo.save.assert_not_awaited()

    async def test_rejects_a_token_the_service_refuses(
        self, use_case, command, user_repo, token_service
    ):
        token_service.decode_refresh_token.side_effect = AuthenticationError("Invalid token")

        with pytest.raises(AuthenticationError):
            await use_case.execute(command)

        user_repo.get_by_id.assert_not_awaited()

    async def test_rejects_a_token_of_a_deleted_user(self, use_case, command, user_repo):
        user_repo.get_by_id.return_value = None

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case.execute(command)

    async def test_rejects_a_deactivated_account(self, use_case, command, user):
        user.deactivate()

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case.execute(command)

    async def test_rejects_a_token_issued_before_the_password_changed(
        self, use_case, command, user
    ):
        user.change_password("new-hash")

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case.execute(command)

    async def test_rotates_on_the_current_version_not_the_one_presented(
        self, use_case, command, token_service, user
    ):
        user.change_password("new-hash")
        token_service.decode_refresh_token.return_value = RefreshClaims(
            user_id=user.id, token_version=user.token_version
        )

        await use_case.execute(command)

        token_service.create_refresh_token.assert_called_once_with(user.id, 1)

    async def test_issues_no_tokens_when_the_refresh_fails(
        self, use_case, command, user_repo, token_service
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(TokenRevokedError):
            await use_case.execute(command)

        token_service.create_access_token.assert_not_called()
        token_service.create_refresh_token.assert_not_called()

    def test_rejects_an_empty_token(self):
        with pytest.raises(ValueError, match="refresh_token"):
            RefreshTokenCommand(refresh_token="")
