from datetime import timedelta
from unittest.mock import AsyncMock, Mock
from zoneinfo import ZoneInfo

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.identity.application.dto.user import ChangePasswordCommand, UpdateUserCommand
from lumen.identity.application.services import IdentityQueryService
from lumen.identity.application.usecases.users import (
    ChangePasswordUseCase,
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    PurgeDeactivatedUsersUseCase,
    ReactivateUserUseCase,
    UpdateUserUseCase,
)
from lumen.identity.application.usecases.users.purge_deactivated_users import RETENTION_PERIOD
from lumen.identity.domain.entities import User
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import IncorrectPasswordError, PasswordlessAccountError
from lumen.identity.domain.interfaces.repositories import IUserRepository
from lumen.identity.domain.interfaces.security import IPasswordHasher
from lumen.shared.domain.mixins import utcnow


@pytest.fixture
def user() -> User:
    return User(
        email="tutor@lumen.io",
        password_hash="hashed",
        full_name="Ada Lovelace",
        role=Role.TUTOR,
    )


@pytest.fixture
def user_repo(user) -> AsyncMock:
    repo = AsyncMock(spec=IUserRepository)
    repo.get_by_id.return_value = user
    return repo


@pytest.fixture
def password_hasher() -> Mock:
    hasher = Mock(spec=IPasswordHasher)
    hasher.hash.return_value = "new-hash"
    hasher.verify.return_value = True
    return hasher


class TestGetCurrentUser:
    @pytest.fixture
    def use_case(self, user_repo) -> GetCurrentUserUseCase:
        return GetCurrentUserUseCase(user_repo)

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


class TestUpdateUser:
    @pytest.fixture
    def use_case(self, user_repo) -> UpdateUserUseCase:
        return UpdateUserUseCase(user_repo)

    async def test_writes_every_field_given(self, use_case, user_repo, user):
        command = UpdateUserCommand(
            full_name="Ada King",
            phone_number="+48221234567",
            avatar_url="https://cdn.lumen.io/ada.png",
            bio="Mathematician",
            timezone="America/New_York",
            locale="pl",
        )

        updated = await use_case.execute(user.id, command)

        assert updated.full_name == "Ada King"
        assert updated.phone == "+48221234567"
        assert updated.avatar_url == "https://cdn.lumen.io/ada.png"
        assert updated.bio == "Mathematician"
        assert updated.timezone == ZoneInfo("America/New_York")
        assert updated.locale == "pl"
        user_repo.save.assert_awaited_once_with(user)

    async def test_keeps_the_fields_left_out(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            avatar_url="https://cdn.lumen.io/ada.png",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        assert updated.full_name == "Ada King"
        assert updated.phone == "+48221234567"
        assert updated.avatar_url == "https://cdn.lumen.io/ada.png"
        assert updated.bio == "Mathematician"
        assert updated.timezone == ZoneInfo("Europe/Warsaw")
        assert updated.locale == "en"

    async def test_bumps_the_update_timestamp(self, use_case, user):
        before = user.updated_at

        updated = await use_case.execute(user.id, UpdateUserCommand(bio="Mathematician"))

        assert updated.updated_at > before

    async def test_leaves_the_email_and_role_alone(self, use_case, user):
        updated = await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        assert updated.email == "tutor@lumen.io"
        assert updated.role is Role.TUTOR

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id, UpdateUserCommand(full_name="Ada King"))

        user_repo.save.assert_not_awaited()

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("full_name", ""),
            ("full_name", "x" * 151),
            ("phone_number", "not-a-phone"),
            ("avatar_url", "x" * 2049),
            ("bio", "x" * 1001),
            ("timezone", "Mars/Olympus"),
            ("locale", "english!"),
        ],
    )
    def test_rejects_an_invalid_field(self, field, value):
        with pytest.raises(ValueError, match=field):
            UpdateUserCommand(**{field: value})


class TestChangePassword:
    @pytest.fixture
    def use_case(self, user_repo, password_hasher) -> ChangePasswordUseCase:
        return ChangePasswordUseCase(user_repo, password_hasher)

    @pytest.fixture
    def command(self) -> ChangePasswordCommand:
        return ChangePasswordCommand(
            current_password="s3cret-password", new_password="n3w-password"
        )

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


class TestDeactivateUser:
    @pytest.fixture
    def use_case(self, user_repo) -> DeactivateUserUseCase:
        return DeactivateUserUseCase(user_repo)

    async def test_marks_the_user_deactivated(self, use_case, user_repo, user):
        await use_case.execute(user.id)

        assert not user.is_active
        user_repo.save.assert_awaited_once_with(user)

    async def test_rejects_a_user_already_deactivated(self, use_case, user_repo, user):
        user.deactivate()

        with pytest.raises(InvalidStateError, match="already deactivated"):
            await use_case.execute(user.id)

        user_repo.save.assert_not_awaited()

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id)


class TestReactivateUser:
    @pytest.fixture
    def use_case(self, user_repo) -> ReactivateUserUseCase:
        return ReactivateUserUseCase(user_repo)

    async def test_clears_the_deactivation(self, use_case, user_repo, user):
        user.deactivate()

        await use_case.execute(user.id)

        assert user.is_active
        user_repo.save.assert_awaited_once_with(user)

    async def test_rejects_a_user_already_active(self, use_case, user_repo, user):
        with pytest.raises(InvalidStateError, match="already active"):
            await use_case.execute(user.id)

        user_repo.save.assert_not_awaited()

    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case.execute(user.id)


class TestPurgeDeactivatedUsers:
    @pytest.fixture
    def use_case(self, user_repo) -> PurgeDeactivatedUsersUseCase:
        user_repo.delete_deactivated_before.return_value = 3
        return PurgeDeactivatedUsersUseCase(user_repo)

    async def test_reports_how_many_were_removed(self, use_case):
        assert await use_case.execute() == 3

    async def test_spares_anyone_deactivated_inside_the_retention_period(self, use_case, user_repo):
        await use_case.execute()

        cutoff = user_repo.delete_deactivated_before.await_args.args[0]
        assert utcnow() - RETENTION_PERIOD - cutoff < timedelta(seconds=1)


class TestIdentityQueryService:
    @pytest.fixture
    def service(self, user_repo) -> IdentityQueryService:
        return IdentityQueryService(user_repo)

    async def test_summarises_a_user_found_by_id(self, service, user):
        summary = await service.get_by_id(user.id)

        assert summary is not None
        assert summary.id == user.id
        assert summary.full_name == "Ada Lovelace"
        assert summary.email == "tutor@lumen.io"
        assert summary.role is Role.TUTOR

    async def test_carries_no_password_hash(self, service, user):
        summary = await service.get_by_id(user.id)

        assert not hasattr(summary, "password_hash")

    async def test_returns_nothing_for_an_unknown_id(self, service, user_repo, user):
        user_repo.get_by_id.return_value = None

        assert await service.get_by_id(user.id) is None

    async def test_summarises_a_user_found_by_email(self, service, user_repo, user):
        user_repo.get_by_email.return_value = user

        summary = await service.get_by_email("tutor@lumen.io")

        assert summary is not None
        assert summary.id == user.id

    async def test_returns_nothing_for_an_unknown_email(self, service, user_repo):
        user_repo.get_by_email.return_value = None

        assert await service.get_by_email("ghost@lumen.io") is None

    async def test_summarises_a_batch(self, service, user_repo, user):
        user_repo.get_by_ids.return_value = [user]

        summaries = await service.get_by_ids([user.id])

        assert [summary.id for summary in summaries] == [user.id]

    async def test_returns_an_empty_batch(self, service, user_repo):
        user_repo.get_by_ids.return_value = []

        assert await service.get_by_ids([]) == []
