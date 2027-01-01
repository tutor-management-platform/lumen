from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.storage import FileStorage
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.users import (
    RETENTION_PERIOD,
    ChangePasswordCommand,
    ChangePasswordUseCase,
    DeactivateUserUseCase,
    GetCurrentUserUseCase,
    GetTutorProfileUseCase,
    GetUserProfileUseCase,
    GetUserSummariesUseCase,
    GetUserSummaryByEmailUseCase,
    GetUserSummaryUseCase,
    PurgeDeactivatedUsersUseCase,
    ReactivateUserUseCase,
    UpdateUserCommand,
    UpdateUserUseCase,
    UserSummary,
)
from lumen.identity.domain.exceptions import (
    IncorrectPasswordError,
    PasswordlessAccountError,
    UserDeactivatedError,
)
from lumen.identity.domain.user import TutorProfile
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import InvalidStateError, ResourceNotFoundError, StorageUnavailableError


@pytest.fixture
def user_repo(user_repo, user) -> AsyncMock:
    user_repo.get_by_id.return_value = user
    user_repo.get_for_update.return_value = user
    return user_repo


@pytest.fixture
def password_hasher(password_hasher) -> AsyncMock:
    password_hasher.hash.return_value = "new-hash"
    return password_hasher


class TestGetUserSummaries:
    # GIVEN a user with an avatar and a user without one
    # WHEN the users are requested by a list of ids
    # THEN all are read at once, and only the first has a photo, signed without a look into S3
    async def test_returns_the_summaries_of_the_users(self, user_repo, user):
        storage = AsyncMock(spec=FileStorage)
        storage.generate_presigned_download_url.return_value = "https://storage.test/a"
        other = user.model_copy(update={"id": UserId(uuid4())})
        user.change_avatar(f"{user.avatar_prefix}/019273a4.png")
        user_repo.get_by_ids.return_value = [user, other]

        found = await GetUserSummariesUseCase(user_repo, storage)([user.id, other.id])

        assert found == [UserSummary.of(user, "https://storage.test/a"), UserSummary.of(other)]
        user_repo.get_by_ids.assert_awaited_once_with([user.id, other.id])
        storage.generate_presigned_download_url.assert_awaited_once_with(
            f"{user.avatar_prefix}/019273a4.png", "019273a4.png", inline=True, check_exists=False
        )


class TestGetUserSummary:
    # GIVEN an existing user
    # WHEN the summary of the user is requested by id
    # THEN it has the name and the address of this user
    async def test_returns_the_summary_of_the_user(self, user_repo, user):
        found = await GetUserSummaryUseCase(user_repo)(user.id)

        assert found == UserSummary.of(user)
        user_repo.get_by_id.assert_awaited_once_with(user.id)

    # GIVEN an id that belongs to no user
    # WHEN the summary of the user is requested by it
    # THEN there is no summary, and no error is raised
    async def test_answers_none_for_an_unknown_user(self, user_repo, user):
        user_repo.get_by_id.return_value = None

        assert await GetUserSummaryUseCase(user_repo)(user.id) is None


class TestGetUserSummaryByEmail:
    # GIVEN an existing user
    # WHEN the summary of the user is requested by email
    # THEN it has the name and the address of this user
    async def test_returns_the_summary_of_the_user(self, user_repo, user):
        user_repo.get_by_email.return_value = user

        found = await GetUserSummaryByEmailUseCase(user_repo)(user.email)

        assert found == UserSummary.of(user)
        user_repo.get_by_email.assert_awaited_once_with(user.email)

    # GIVEN an address without an account
    # WHEN the summary of the user is requested by it
    # THEN there is no summary, and no error is raised
    async def test_answers_none_for_an_address_without_an_account(self, user_repo):
        user_repo.get_by_email.return_value = None

        assert await GetUserSummaryByEmailUseCase(user_repo)("nobody@lumen.io") is None


class TestGetCurrentUser:
    @pytest.fixture
    def use_case(self, user_repo) -> GetCurrentUserUseCase:
        return GetCurrentUserUseCase(user_repo)

    # GIVEN an existing user
    # WHEN the user is requested by id
    # THEN this user is returned
    async def test_returns_the_user(self, use_case, user_repo, user):
        assert await use_case(user.id) is user
        user_repo.get_by_id.assert_awaited_once_with(user.id)

    # GIVEN an id that belongs to no user
    # WHEN the user is requested by it
    # THEN the user is reported as not found
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match=str(user.id)):
            await use_case(user.id)

    # GIVEN a deactivated user
    # WHEN the user is requested by id
    # THEN this user is returned too
    async def test_returns_a_deactivated_user_too(self, use_case, user):
        user.deactivate()

        assert await use_case(user.id) is user


# GIVEN a tutor with a profile
# WHEN the profile is requested
# THEN the profile of this tutor is returned
async def test_reads_the_profile_of_the_tutor(tutor_profile_repo, user):
    profile = TutorProfile(user_id=user.id)
    tutor_profile_repo.get_by_user_id.return_value = profile

    assert await GetTutorProfileUseCase(tutor_profile_repo)(user.id) is profile
    tutor_profile_repo.get_by_user_id.assert_awaited_once_with(user.id)


class TestGetUserProfile:
    @pytest.fixture
    def use_case(self, user_repo, file_storage) -> GetUserProfileUseCase:
        return GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage)

    # GIVEN a user with a password and without an avatar
    # WHEN the profile is requested
    # THEN it has the data of the user, no photo and the sign of a password
    async def test_returns_the_profile_of_the_user(self, use_case, user):
        profile = await use_case(user.id)

        assert (profile.id, profile.email, profile.photo_url, profile.has_password) == (
            user.id,
            user.email,
            None,
            True,
        )

    # GIVEN an id that belongs to no user
    # WHEN the profile is requested
    # THEN the user is reported as not found
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match=str(user.id)):
            await use_case(user.id)

    # GIVEN a user with an avatar
    # WHEN the profile is requested
    # THEN the photo is a signed link that the browser shows inline
    async def test_signs_an_inline_link_to_the_avatar(self, user_repo, user):
        storage = AsyncMock(spec=FileStorage)
        storage.generate_presigned_download_url.return_value = "https://storage.test/a"
        user.change_avatar(f"{user.avatar_prefix}/019273a4.png")

        profile = await GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), storage)(user.id)

        assert profile.photo_url == "https://storage.test/a"
        storage.generate_presigned_download_url.assert_awaited_once_with(
            f"{user.avatar_prefix}/019273a4.png", "019273a4.png", inline=True, check_exists=True
        )

    # GIVEN an avatar whose file is missing or whose storage is unavailable
    # WHEN the profile is requested
    # THEN the profile has no photo, and no error is raised
    @pytest.mark.parametrize(
        "error",
        [ResourceNotFoundError("File", "k"), StorageUnavailableError("down")],
        ids=["file-missing", "storage-down"],
    )
    async def test_has_no_photo_when_the_link_cannot_be_signed(self, user_repo, user, error):
        storage = AsyncMock(spec=FileStorage)
        storage.generate_presigned_download_url.side_effect = error
        user.change_avatar(f"{user.avatar_prefix}/019273a4.png")

        assert (
            await GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), storage)(user.id)
        ).photo_url is None


class TestUpdateUser:
    @pytest.fixture
    def use_case(self, uow, user_repo, file_storage) -> UpdateUserUseCase:
        return UpdateUserUseCase(
            uow, user_repo, GetUserProfileUseCase(GetCurrentUserUseCase(user_repo), file_storage)
        )

    # GIVEN an existing user
    # WHEN every field of the profile is updated
    # THEN the user has the new values and is stored
    async def test_writes_every_field_given(self, use_case, user_repo, user):
        command = UpdateUserCommand(
            full_name="Ada King",
            phone_number="+48221234567",
            bio="Mathematician",
            timezone="America/New_York",
            locale="pl",
        )

        updated = await use_case(user.id, command)

        assert (
            updated.full_name,
            updated.phone,
            updated.bio,
            updated.timezone,
            updated.locale,
        ) == ("Ada King", "+48221234567", "Mathematician", ZoneInfo("America/New_York"), "pl")
        user_repo.update.assert_awaited_once_with(user)

    # GIVEN a user with every field of the profile filled
    # WHEN only a new name is sent
    # THEN the name changes, and the other fields keep their values
    async def test_keeps_the_fields_left_out(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case(user.id, UpdateUserCommand(full_name="Ada King"))

        assert (
            updated.full_name,
            updated.phone,
            updated.bio,
            updated.timezone,
            updated.locale,
        ) == ("Ada King", "+48221234567", "Mathematician", ZoneInfo("Europe/Warsaw"), "en")

    # GIVEN a user with a phone number and a bio
    # WHEN both are sent as null
    # THEN both are cleared, and the name stays
    async def test_clears_the_phone_and_bio_sent_as_null(self, use_case, user):
        user.update_profile(
            full_name="Ada Lovelace",
            phone="+48221234567",
            bio="Mathematician",
            timezone=ZoneInfo("Europe/Warsaw"),
            locale="en",
        )

        updated = await use_case(user.id, UpdateUserCommand(phone_number=None, bio=None))

        assert (updated.phone, updated.bio, updated.full_name) == (None, None, "Ada Lovelace")

    # GIVEN an id that belongs to no user
    # WHEN the profile is updated
    # THEN the user is reported as not found, and nothing is stored
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id, UpdateUserCommand(full_name="Ada King"))

        user_repo.update.assert_not_awaited()

    # GIVEN a name, a bio or a language outside the limits
    # WHEN a command to update the profile is built
    # THEN the value is refused
    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("full_name", ""),
            ("full_name", "x" * 151),
            ("bio", "x" * 1001),
            ("locale", "english!"),
        ],
        ids=["name-empty", "name-too-long", "bio-too-long", "locale-unknown"],
    )
    def test_rejects_an_invalid_field(self, field, value):
        with pytest.raises(ValueError, match=field):
            UpdateUserCommand(**{field: value})


class TestChangePassword:
    @pytest.fixture
    def use_case(self, uow, user_repo, password_hasher, token_service) -> ChangePasswordUseCase:
        return ChangePasswordUseCase(uow, user_repo, password_hasher, token_service)

    @pytest.fixture
    def command(self) -> ChangePasswordCommand:
        return ChangePasswordCommand(
            current_password="s3cret-password", new_password="n3w-password"
        )

    # GIVEN a user who gives the right current password
    # WHEN the password is changed
    # THEN the hash of the new password is stored
    async def test_stores_the_hash_of_the_new_password(
        self, use_case, command, user_repo, password_hasher, user
    ):
        await use_case(user.id, command)

        password_hasher.verify.assert_called_once_with("s3cret-password", "hashed")
        password_hasher.hash.assert_called_once_with("n3w-password")
        assert user.password_hash == "new-hash"
        user_repo.update.assert_awaited_once_with(user)

    # GIVEN a user whose tokens carry version 4
    # WHEN the password is changed
    # THEN the change is committed and the returned refresh token carries version 5
    async def test_returns_tokens_signed_with_the_next_version(
        self, use_case, command, token_service, user, uow
    ):
        user.token_version = 4

        tokens = await use_case(user.id, command)

        assert tokens == TokenPair(access_token="access-token", refresh_token="refresh-token")
        token_service.create_access_token.assert_called_once_with(user.id, user.email, user.role)
        token_service.create_refresh_token.assert_called_once_with(user.id, 5)
        uow.commit.assert_awaited_once()

    # GIVEN a user who mistypes the current password
    # WHEN the password is changed
    # THEN the change is refused, the account stays as it was and no token is signed
    async def test_rejects_a_wrong_current_password(
        self, use_case, command, user_repo, password_hasher, token_service, user
    ):
        password_hasher.verify.return_value = False

        with pytest.raises(IncorrectPasswordError, match="incorrect"):
            await use_case(user.id, command)

        assert (user.password_hash, user.token_version) == ("hashed", 0)
        user_repo.update.assert_not_awaited()
        token_service.create_refresh_token.assert_not_called()

    # GIVEN a user who only signs in with Google
    # WHEN the password is changed
    # THEN the change is refused, the account stays as it was and no token is signed
    async def test_rejects_an_account_without_a_password(
        self, use_case, command, user_repo, password_hasher, token_service, user
    ):
        user.password_hash = None

        with pytest.raises(PasswordlessAccountError, match="OAuth"):
            await use_case(user.id, command)

        password_hasher.verify.assert_not_called()
        assert (user.password_hash, user.token_version) == (None, 0)
        user_repo.update.assert_not_awaited()
        token_service.create_refresh_token.assert_not_called()

    # GIVEN a deactivated user who knows the current password
    # WHEN the password is changed
    # THEN the change is refused, the account stays as it was and no token is signed
    async def test_rejects_a_deactivated_account(
        self, use_case, command, user_repo, token_service, user
    ):
        user.deactivate()

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(user.id, command)

        assert (user.password_hash, user.token_version) == ("hashed", 0)
        user_repo.update.assert_not_awaited()
        token_service.create_refresh_token.assert_not_called()

    # GIVEN a user who no longer exists
    # WHEN the password is changed
    # THEN the change is refused because the user is not found
    async def test_rejects_an_unknown_user(self, use_case, command, user_repo, user):
        user_repo.get_for_update.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id, command)

    # GIVEN a new password that is too short or too long
    # WHEN a command to change the password is built
    # THEN the password is refused
    @pytest.mark.parametrize("new_password", ["short", "x" * 129], ids=["too-short", "too-long"])
    def test_rejects_a_new_password_outside_the_allowed_length(self, new_password):
        with pytest.raises(ValueError, match="new_password"):
            ChangePasswordCommand(current_password="s3cret-password", new_password=new_password)


class TestDeactivateUser:
    @pytest.fixture
    def use_case(self, uow, user_repo) -> DeactivateUserUseCase:
        return DeactivateUserUseCase(uow, user_repo)

    # GIVEN an active user
    # WHEN the user is deactivated
    # THEN the user is inactive and stored
    async def test_marks_the_user_deactivated(self, use_case, user_repo, user):
        await use_case(user.id)

        assert not user.is_active
        user_repo.update.assert_awaited_once_with(user)

    # GIVEN a deactivated user
    # WHEN the user is deactivated again
    # THEN the request is refused, and nothing is stored
    async def test_rejects_a_user_already_deactivated(self, use_case, user_repo, user):
        user.deactivate()

        with pytest.raises(InvalidStateError, match="already deactivated"):
            await use_case(user.id)

        user_repo.update.assert_not_awaited()

    # GIVEN an id that belongs to no user
    # WHEN the user is deactivated
    # THEN the user is reported as not found
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id)


class TestReactivateUser:
    @pytest.fixture
    def use_case(self, uow, user_repo) -> ReactivateUserUseCase:
        return ReactivateUserUseCase(uow, user_repo)

    # GIVEN a deactivated user
    # WHEN the user is reactivated
    # THEN the user is active and stored
    async def test_clears_the_deactivation(self, use_case, user_repo, user):
        user.deactivate()

        await use_case(user.id)

        assert user.is_active
        user_repo.update.assert_awaited_once_with(user)

    # GIVEN an active user
    # WHEN the user is reactivated
    # THEN the request is refused, and nothing is stored
    async def test_rejects_a_user_already_active(self, use_case, user_repo, user):
        with pytest.raises(InvalidStateError, match="already active"):
            await use_case(user.id)

        user_repo.update.assert_not_awaited()

    # GIVEN an id that belongs to no user
    # WHEN the user is reactivated
    # THEN the user is reported as not found
    async def test_rejects_an_unknown_user(self, use_case, user_repo, user):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(user.id)


class TestPurgeDeactivatedUsers:
    @pytest.fixture
    def use_case(self, uow, user_repo, file_storage) -> PurgeDeactivatedUsersUseCase:
        user_repo.delete_deactivated_before.return_value = [
            "avatars/a/1.png",
            None,
            "avatars/c/3.png",
        ]
        return PurgeDeactivatedUsersUseCase(uow, user_repo, file_storage)

    # GIVEN three users whose retention period is over
    # WHEN the purge runs
    # THEN it reports three removed users
    async def test_reports_how_many_were_removed(self, use_case):
        assert await use_case() == 3

    # GIVEN the retention period of deactivated users
    # WHEN the purge runs
    # THEN only the users deactivated before this period are removed
    async def test_spares_anyone_deactivated_inside_the_retention_period(self, use_case, user_repo):
        await use_case()

        cutoff = user_repo.delete_deactivated_before.await_args.args[0]
        assert utcnow() - RETENTION_PERIOD - cutoff < timedelta(seconds=1)

    # GIVEN three users to remove, two of them with an avatar
    # WHEN the purge runs
    # THEN the files of both avatars are deleted
    async def test_removes_the_avatars_of_purged_users(self, use_case, file_storage):
        await use_case()

        assert file_storage.deleted == ["avatars/a/1.png", "avatars/c/3.png"]

    # GIVEN two avatars, and a storage that fails to delete the first one
    # WHEN the purge runs
    # THEN the second one is still deleted, and both users are counted
    async def test_keeps_removing_avatars_after_a_failed_delete(self, uow, user_repo):
        user_repo.delete_deactivated_before.return_value = ["avatars/a/1.png", "avatars/c/3.png"]
        storage = AsyncMock(spec=FileStorage)
        storage.delete_object.side_effect = [StorageUnavailableError("down"), None]

        assert await PurgeDeactivatedUsersUseCase(uow, user_repo, storage)() == 2

        assert storage.delete_object.await_count == 2
