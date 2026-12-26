import re
from unittest.mock import AsyncMock, Mock

import pytest

from lumen.identity.application.auth import (
    LoginCommand,
    LoginUserUseCase,
    RefreshTokenCommand,
    RefreshTokenUseCase,
    RegisterUserCommand,
    RegisterUserUseCase,
    TokenPair,
)
from lumen.identity.application.ports import RefreshClaims
from lumen.identity.domain.exceptions import (
    InvalidCredentialsError,
    TokenRevokedError,
    UserDeactivatedError,
)
from lumen.identity.domain.user import Role, TutorProfile
from lumen.shared.errors import AuthenticationError, ResourceAlreadyExistsError


@pytest.fixture
def user_repo(user_repo):
    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    return user_repo


class TestRegisterUser:
    @pytest.fixture
    def use_case(self, uow, user_repo, tutor_profile_repo, password_hasher) -> RegisterUserUseCase:
        return RegisterUserUseCase(uow, user_repo, tutor_profile_repo, password_hasher)

    @pytest.fixture
    def command(self) -> RegisterUserCommand:
        return RegisterUserCommand(
            email="tutor@lumen.io",
            password="s3cret-password",
            full_name="Ada Lovelace",
            role=Role.TUTOR,
        )

    # GIVEN an email address that is not registered
    # WHEN a tutor registers with it
    # THEN the user is stored with the hash of the password and saved
    async def test_stores_the_user_with_the_hash_of_the_given_password(
        self, use_case, command, user_repo, password_hasher, uow
    ):
        await use_case(command)

        saved = user_repo.create.await_args.args[0]
        assert (saved.email, saved.full_name, saved.role, saved.password_hash) == (
            "tutor@lumen.io",
            "Ada Lovelace",
            Role.TUTOR,
            "hashed",
        )
        password_hasher.hash.assert_awaited_once_with("s3cret-password")
        uow.commit.assert_awaited_once()

    # GIVEN an email address that is not registered
    # WHEN a tutor registers with it
    # THEN a tutor profile is created for the new user
    async def test_creates_a_profile_for_a_tutor(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        await use_case(command)

        profile = tutor_profile_repo.create.await_args.args[0]
        assert isinstance(profile, TutorProfile)
        assert profile.user_id == user_repo.create.await_args.args[0].id

    # GIVEN an email address that is not registered
    # WHEN a student registers with it
    # THEN no tutor profile is created
    async def test_creates_no_profile_for_a_student(self, use_case, command, tutor_profile_repo):
        await use_case(command.model_copy(update={"role": Role.STUDENT}))

        tutor_profile_repo.create.assert_not_awaited()

    # GIVEN an email address that is already registered
    # WHEN a tutor registers with it
    # THEN the address is refused, and nothing is stored
    async def test_rejects_an_email_already_registered(
        self, use_case, command, user_repo, tutor_profile_repo
    ):
        user_repo.exists_by_email.return_value = True

        with pytest.raises(ResourceAlreadyExistsError, match=re.escape("tutor@lumen.io")):
            await use_case(command)

        user_repo.create.assert_not_awaited()
        tutor_profile_repo.create.assert_not_awaited()

    # GIVEN a password that is too short or too long
    # WHEN a command to register is built
    # THEN the password is refused
    @pytest.mark.parametrize("password", ["short", "x" * 129], ids=["too-short", "too-long"])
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
    def use_case(self, uow, user_repo, password_hasher, token_service) -> LoginUserUseCase:
        return LoginUserUseCase(uow, user_repo, password_hasher, token_service)

    @pytest.fixture
    def command(self) -> LoginCommand:
        return LoginCommand(email="tutor@lumen.io", password="s3cret-password")

    # GIVEN a user with the right password
    # WHEN the user logs in
    # THEN the access and refresh tokens are signed for this user
    async def test_returns_a_pair_signed_for_the_user_found(
        self, use_case, command, user_repo, token_service, user
    ):
        user_repo.get_by_email.return_value = user

        tokens = await use_case(command)

        assert tokens == TokenPair(access_token="access-token", refresh_token="refresh-token")
        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    # GIVEN a user who gives the right password
    # WHEN they log in
    # THEN the time of the login is committed and no other field of the user is written
    async def test_records_the_login(self, use_case, command, user_repo, uow, user):
        user_repo.get_by_email.return_value = user

        await use_case(command)

        user_repo.record_login.assert_awaited_once_with(user)
        assert user.last_login_at is not None
        user_repo.update.assert_not_awaited()
        uow.commit.assert_awaited_once()

    # GIVEN a user who mistypes the password
    # WHEN they log in
    # THEN the login is refused and not recorded
    async def test_rejects_a_wrong_password_without_recording_a_login(
        self, use_case, command, user_repo, password_hasher, user
    ):
        user_repo.get_by_email.return_value = user
        password_hasher.verify.return_value = False

        with pytest.raises(InvalidCredentialsError):
            await use_case(command)

        user_repo.record_login.assert_not_awaited()

    # GIVEN an address without an account, and an account that only signs in with Google
    # WHEN somebody logs in to each of them with a password
    # THEN both errors are the same
    async def test_hides_whether_the_account_exists_or_uses_social_login(
        self, use_case, command, user_repo, make_user
    ):
        user_repo.get_by_email.return_value = None
        with pytest.raises(InvalidCredentialsError) as unknown:
            await use_case(command)

        user_repo.get_by_email.return_value = make_user(password_hash=None)
        with pytest.raises(InvalidCredentialsError) as social:
            await use_case(command)

        assert str(unknown.value) == str(social.value)

    # GIVEN an address without an account
    # WHEN somebody logs in with it
    # THEN the time of a password check is spent, and no token is signed
    async def test_spends_a_verification_and_issues_nothing_when_no_user_matches(
        self, use_case, command, user_repo, password_hasher, token_service
    ):
        user_repo.get_by_email.return_value = None

        with pytest.raises(InvalidCredentialsError):
            await use_case(command)

        password_hasher.spend_verify_time.assert_awaited_once_with("s3cret-password")
        token_service.create_access_token.assert_not_called()

    # GIVEN a deactivated user with the right password
    # WHEN the user logs in
    # THEN the login is refused because the account is deactivated
    async def test_rejects_a_deactivated_account(self, use_case, command, user_repo, user):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(command)


class TestRefreshToken:
    @pytest.fixture
    def token_service(self, token_service, user) -> Mock:
        token_service.decode_refresh_token.return_value = RefreshClaims(
            user_id=user.id, token_version=user.token_version
        )
        return token_service

    @pytest.fixture
    def user_repo(self, user_repo, user) -> AsyncMock:
        user_repo.get_by_id.return_value = user
        return user_repo

    @pytest.fixture
    def use_case(self, user_repo, token_service) -> RefreshTokenUseCase:
        return RefreshTokenUseCase(user_repo, token_service)

    @pytest.fixture
    def command(self) -> RefreshTokenCommand:
        return RefreshTokenCommand(refresh_token="old-refresh-token")

    # GIVEN a valid refresh token of a user
    # WHEN it is refreshed
    # THEN a new pair of tokens is signed for this user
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

    # GIVEN a user whose tokens carry version 3
    # WHEN the refresh token is refreshed
    # THEN the new refresh token carries version 3
    async def test_signs_with_the_current_token_version(
        self, use_case, command, user, token_service
    ):
        user.token_version = 3
        token_service.decode_refresh_token.return_value = RefreshClaims(
            user_id=user.id, token_version=3
        )

        await use_case(command)

        token_service.create_refresh_token.assert_called_once_with(user.id, 3)

    # GIVEN a refresh token that the token service refuses
    # WHEN it is refreshed
    # THEN the error is passed on, and no user is looked up
    async def test_rejects_a_token_the_service_refuses(
        self, use_case, command, user_repo, token_service
    ):
        token_service.decode_refresh_token.side_effect = AuthenticationError("Invalid token")

        with pytest.raises(AuthenticationError):
            await use_case(command)

        user_repo.get_by_id.assert_not_awaited()

    # GIVEN a refresh token of a user who no longer exists
    # WHEN it is refreshed
    # THEN it is refused as revoked, and no token is signed
    async def test_rejects_a_token_of_a_deleted_user_without_signing(
        self, use_case, command, user_repo, token_service
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case(command)

        token_service.create_access_token.assert_not_called()
        token_service.create_refresh_token.assert_not_called()

    # GIVEN a refresh token issued before the password was replaced
    # WHEN it is refreshed
    # THEN it is refused as revoked and no new token is signed
    async def test_rejects_a_token_issued_before_the_password_was_reset(
        self, use_case, command, user, token_service
    ):
        user.change_password("new-hash")

        with pytest.raises(TokenRevokedError, match="revoked"):
            await use_case(command)

        token_service.create_refresh_token.assert_not_called()

    # GIVEN a valid refresh token of a deactivated user
    # WHEN it is refreshed
    # THEN it is refused because the account is deactivated
    async def test_rejects_a_deactivated_account(self, use_case, command, user):
        user.deactivate()

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(command)
