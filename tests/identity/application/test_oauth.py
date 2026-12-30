from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.google import GoogleClient
from lumen.core.outbox import Outbox
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.oauth import (
    IntegrationPermissionsChanged,
    OAuthLoginUseCase,
    OAuthUserInfo,
)
from lumen.identity.domain.exceptions import RoleRequiredError, UserDeactivatedError
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.user import Role, TutorProfile
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import ExternalServiceError, ResourceNotFoundError, StorageUnavailableError

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


@pytest.fixture
def user_repo(user_repo):
    def stored(user_id):
        created = user_repo.create.await_args
        return created.args[0] if created else user_repo.get_by_email.return_value

    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    user_repo.get_for_update.side_effect = stored
    return user_repo


@pytest.fixture
def google() -> AsyncMock:
    client = AsyncMock(spec=GoogleClient)
    client.download_photo.return_value = (b"png-bytes", "image/png")
    return client


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def use_case(
    uow,
    user_repo,
    oauth_connection_repo,
    tutor_profile_repo,
    token_service,
    file_storage,
    google,
    outbox,
) -> OAuthLoginUseCase:
    return OAuthLoginUseCase(
        uow,
        user_repo,
        oauth_connection_repo,
        tutor_profile_repo,
        token_service,
        file_storage,
        google,
        outbox,
    )


@pytest.fixture
def info() -> OAuthUserInfo:
    return OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        email="tutor@lumen.io",
        full_name="Ada Lovelace",
        photo_url="https://lh3.googleusercontent.com/ada",
        access_token="google-access",
        refresh_token="google-refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope="openid email profile",
    )


@pytest.fixture
def existing_connection(user) -> OAuthConnection:
    return OAuthConnection(
        user_id=user.id,
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        access_token="stale-access",
        refresh_token="first-consent-refresh",
    )


class TestFirstEverLogin:
    # GIVEN a Google account whose address is not registered
    # WHEN its owner signs in as a tutor
    # THEN a user without a password and a tutor profile are created, and tokens are signed for them
    async def test_creates_a_passwordless_tutor_with_a_profile_and_signs_the_pair_for_them(
        self, use_case, info, user_repo, tutor_profile_repo, token_service
    ):
        tokens = await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        assert (created.email, created.full_name, created.role, created.password_hash) == (
            "tutor@lumen.io",
            "Ada Lovelace",
            Role.TUTOR,
            None,
        )
        assert tutor_profile_repo.create.await_args.args[0] == TutorProfile(user_id=created.id)
        assert tokens == TokenPair(access_token="access-token", refresh_token="refresh-token")
        token_service.create_refresh_token.assert_called_once_with(created.id, 0)

    # GIVEN a Google account whose address is not registered
    # WHEN its owner signs in as a student
    # THEN a student without a tutor profile is created, and the token carries this role
    async def test_creates_a_student_without_a_tutor_profile_and_signs_for_that_role(
        self, use_case, info, user_repo, tutor_profile_repo, token_service
    ):
        await use_case(info, Role.STUDENT)

        created = user_repo.create.await_args.args[0]
        assert created.role is Role.STUDENT
        tutor_profile_repo.create.assert_not_awaited()
        token_service.create_access_token.assert_called_once_with(
            created.id, "tutor@lumen.io", Role.STUDENT
        )

    # GIVEN a new user with a photo at Google
    # WHEN the user signs in for the first time
    # THEN the photo is copied to the storage and is the avatar of the user
    async def test_copies_the_provider_photo_into_storage(
        self, use_case, info, user_repo, file_storage, google
    ):
        await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        google.download_photo.assert_awaited_once_with("https://lh3.googleusercontent.com/ada")
        assert created.avatar_key.startswith(f"avatars/{created.id}/")
        assert created.avatar_key.endswith(".png")
        assert file_storage.stored[created.avatar_key].content_type == "image/png"

    # GIVEN a new user with a photo at Google
    # WHEN the user signs in for the first time
    # THEN the photo is downloaded only after the account is saved
    async def test_imports_the_photo_only_after_the_account_is_saved(
        self, use_case, info, uow, google
    ):
        def download(url):
            uow.commit.assert_awaited_once()
            return b"png-bytes", "image/png"

        google.download_photo.side_effect = download

        await use_case(info, Role.TUTOR)

        assert uow.commit.await_count == 2

    # GIVEN a photo that cannot be downloaded, is not an image or cannot be stored
    # WHEN the user signs in for the first time
    # THEN the account is created without an avatar
    @pytest.mark.parametrize("failure", ["unreachable", "not-an-image", "storage-down"], ids=str)
    async def test_creates_the_account_without_a_photo_when_the_import_fails(
        self, use_case, info, user_repo, google, file_storage, monkeypatch, failure
    ):
        if failure == "unreachable":
            google.download_photo.side_effect = ExternalServiceError("Google is unreachable")
        elif failure == "not-an-image":
            google.download_photo.return_value = (b"<html>", "text/html")
        else:
            monkeypatch.setattr(
                file_storage, "put_object", AsyncMock(side_effect=StorageUnavailableError("down"))
            )

        await use_case(info, Role.TUTOR)

        assert user_repo.create.await_args.args[0].avatar_key is None
        assert file_storage.stored == {}

    # GIVEN a Google account without a photo
    # WHEN the user signs in for the first time
    # THEN nothing is downloaded, and the user has no avatar
    async def test_skips_the_fetch_when_the_provider_has_no_photo(
        self, use_case, info, user_repo, google
    ):
        await use_case(info.model_copy(update={"photo_url": None}), Role.TUTOR)

        google.download_photo.assert_not_awaited()
        assert user_repo.create.await_args.args[0].avatar_key is None

    # GIVEN a Google account without a name
    # WHEN the user signs in for the first time
    # THEN the email address is the name of the user
    async def test_falls_back_to_the_email_when_google_sends_no_name(
        self, use_case, info, user_repo
    ):
        await use_case(info.model_copy(update={"full_name": None}), Role.TUTOR)

        assert user_repo.create.await_args.args[0].full_name == "tutor@lumen.io"

    # GIVEN a Google account whose address is not registered
    # WHEN the user signs in for the first time
    # THEN the connection is stored with the account, its tokens and its scopes
    async def test_records_the_connection(self, use_case, info, oauth_connection_repo, user_repo):
        await use_case(info, Role.TUTOR)

        connection = oauth_connection_repo.create.await_args.args[0]
        assert connection.model_dump(
            include={
                "user_id",
                "provider",
                "provider_user_id",
                "provider_account_email",
                "access_token",
                "refresh_token",
                "scope",
            }
        ) == {
            "user_id": user_repo.create.await_args.args[0].id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "provider_account_email": "tutor@lumen.io",
            "access_token": "google-access",
            "refresh_token": "google-refresh",
            "scope": "openid email profile",
        }

    # GIVEN a Google account whose address is not registered
    # WHEN its owner signs in without choosing a role
    # THEN the role is requested, and nothing is created
    async def test_asks_for_a_role_without_one_and_creates_nothing(
        self, use_case, info, user_repo, tutor_profile_repo, oauth_connection_repo, uow
    ):
        with pytest.raises(RoleRequiredError):
            await use_case(info)

        user_repo.create.assert_not_awaited()
        tutor_profile_repo.create.assert_not_awaited()
        oauth_connection_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestLinkingAnExistingAccount:
    # GIVEN an account registered with a password under the address of the Google account
    # WHEN its owner signs in with Google for the first time
    # THEN Google is linked to that account and its name, photo and role stay
    async def test_links_google_to_the_existing_account_and_keeps_its_profile(
        self,
        use_case,
        info,
        user_repo,
        oauth_connection_repo,
        tutor_profile_repo,
        token_service,
        google,
        user,
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        user_repo.create.assert_not_awaited()
        assert user_repo.update.await_args.args[0] is user
        assert oauth_connection_repo.create.await_args.args[0].user_id == user.id
        assert (user.full_name, user.avatar_key) == ("Ada Lovelace", None)
        tutor_profile_repo.create.assert_not_awaited()
        google.download_photo.assert_not_awaited()
        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )

    # GIVEN an account registered with a password by somebody who never proved the address
    # WHEN the owner of the address signs in with Google
    # THEN one commit saves the link, the missing password and the next token version
    async def test_revokes_the_password_and_the_earlier_tokens_in_the_commit_that_links_google(
        self, use_case, info, uow, user_repo, oauth_connection_repo, user
    ):
        user_repo.get_by_email.return_value = user
        saved = []
        user_repo.update.side_effect = lambda user: saved.append(
            (user.password_hash, user.token_version)
        )

        def commit():
            oauth_connection_repo.create.assert_awaited_once()
            assert saved == [(None, 1)]

        uow.commit.side_effect = commit

        await use_case(info)

        uow.commit.assert_awaited_once()

    # GIVEN an account whose tokens carry version 4
    # WHEN the owner of the address signs in with Google for the first time
    # THEN the refresh token of this sign-in carries version 5
    async def test_signs_the_new_pair_with_the_version_that_outlives_the_revocation(
        self, use_case, info, user_repo, token_service, make_user
    ):
        user = make_user(token_version=4)
        user_repo.get_by_email.return_value = user

        await use_case(info)

        token_service.create_refresh_token.assert_called_once_with(user.id, 5)

    # GIVEN an account with the Google account and the Meet grant of a stranger
    # WHEN the owner signs in with another Google account and Google sends no refresh token
    # THEN the same row holds only what Google sent for the owner
    async def test_replaces_the_google_account_connected_before_and_keeps_none_of_its_grant(
        self, use_case, info, user_repo, oauth_connection_repo, existing_connection, user
    ):
        existing_connection.provider_user_id = "stranger-sub"
        existing_connection.provider_account_email = "stranger@gmail.com"
        existing_connection.scope = f"openid email profile {MEET_SCOPE}"
        user_repo.get_by_email.return_value = user
        oauth_connection_repo.get_by_user_id.return_value = existing_connection

        await use_case(info.model_copy(update={"refresh_token": None}))

        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(
            user.id, OAuthProvider.GOOGLE, for_update=True
        )
        oauth_connection_repo.create.assert_not_awaited()
        [replaced] = oauth_connection_repo.update.await_args.args
        assert replaced.model_dump(exclude={"created_at", "updated_at"}) == {
            "id": existing_connection.id,
            "user_id": user.id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "provider_account_email": "tutor@lumen.io",
            "access_token": "google-access",
            "refresh_token": None,
            "token_expires_at": info.token_expires_at,
            "scope": "openid email profile",
        }

    # GIVEN an account with another Google account connected
    # WHEN the owner signs in with their own and it takes the place of the earlier one
    # THEN the commit also saves the event that the Google permissions changed
    async def test_announces_the_replaced_google_account_before_the_commit(
        self,
        use_case,
        info,
        uow,
        user_repo,
        oauth_connection_repo,
        outbox,
        existing_connection,
        user,
    ):
        user_repo.get_by_email.return_value = user
        oauth_connection_repo.get_by_user_id.return_value = existing_connection
        uow.commit.side_effect = lambda: outbox.enqueue.assert_awaited_once_with(
            existing_connection.id,
            IntegrationPermissionsChanged(user_id=user.id, provider=OAuthProvider.GOOGLE),
        )

        await use_case(info)

        uow.commit.assert_awaited_once()

    # GIVEN a sign-in that replaces no other Google account
    # WHEN it links Google for the first time, creates the account or finds the connection
    # THEN no event about changed permissions goes out
    @pytest.mark.parametrize("sign_in", ["first-link", "new-account", "returning-user"])
    async def test_announces_nothing_when_no_google_account_is_replaced(
        self,
        use_case,
        info,
        user_repo,
        oauth_connection_repo,
        outbox,
        existing_connection,
        user,
        sign_in,
    ):
        if sign_in == "first-link":
            user_repo.get_by_email.return_value = user
        elif sign_in == "returning-user":
            oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
            user_repo.get_by_id.return_value = user

        await use_case(info, Role.TUTOR)

        outbox.enqueue.assert_not_awaited()

    # GIVEN a student registered under the address of the Google account
    # WHEN the student signs in with Google and chooses the role of a tutor
    # THEN the account keeps the role of a student
    async def test_keeps_the_existing_role_when_another_is_chosen(
        self, use_case, info, user_repo, make_user
    ):
        student = make_user(role=Role.STUDENT)
        user_repo.get_by_email.return_value = student

        await use_case(info, Role.TUTOR)

        assert student.role is Role.STUDENT
        user_repo.create.assert_not_awaited()

    # GIVEN a deactivated account under the address of the Google account
    # WHEN its owner signs in with Google
    # THEN the sign-in is refused, no login is recorded, and no token is signed
    async def test_refuses_a_deactivated_account_without_recording_a_login(
        self, use_case, info, user_repo, token_service, user
    ):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(info)

        assert user.last_login_at is None
        token_service.create_access_token.assert_not_called()


class TestReturningUser:
    @pytest.fixture(autouse=True)
    def linked(self, oauth_connection_repo, user_repo, existing_connection, user):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

    # GIVEN a user whose Google account is linked
    # WHEN they sign in with it again
    # THEN the new Google tokens and the time of the login are saved, not the rest of the user
    async def test_signs_in_the_linked_account_with_the_renewed_tokens(
        self,
        use_case,
        info,
        oauth_connection_repo,
        user_repo,
        token_service,
        existing_connection,
        user,
    ):
        await use_case(info)

        user_repo.get_by_id.assert_awaited_once_with(user.id)
        assert existing_connection.access_token == "google-access"
        oauth_connection_repo.update.assert_awaited_once_with(existing_connection)
        assert user.last_login_at is not None
        user_repo.record_login.assert_awaited_once_with(user)
        user_repo.update.assert_not_awaited()
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    # GIVEN a user who already linked Google and set a password
    # WHEN they sign in with the same Google account again
    # THEN the password and the tokens of their other devices keep working
    async def test_keeps_the_password_and_the_earlier_tokens_of_a_returning_user(
        self, use_case, info, user
    ):
        await use_case(info)

        assert (user.password_hash, user.token_version) == ("hashed", 0)

    # GIVEN a connection with the Meet scope, which Google no longer grants
    # WHEN the user signs in again
    # THEN the Meet scope is dropped from the connection
    async def test_forgets_a_permission_google_no_longer_grants(
        self, use_case, info, existing_connection
    ):
        existing_connection.scope = f"openid email profile {MEET_SCOPE}"

        await use_case(info)

        assert existing_connection.scope == "openid email profile"

    # GIVEN a linked Google account whose address has changed at Google
    # WHEN the user signs in again
    # THEN the connection has the new address, and the user keeps the old one
    async def test_follows_the_email_when_it_changed_at_google(
        self, use_case, info, existing_connection, user
    ):
        await use_case(info.model_copy(update={"email": "new@lumen.io"}))

        assert existing_connection.provider_account_email == "new@lumen.io"
        assert user.email == "tutor@lumen.io"

    # GIVEN a connection whose user no longer exists
    # WHEN somebody signs in with this Google account
    # THEN the user is reported as not found
    async def test_refuses_a_connection_whose_user_is_gone(self, use_case, info, user_repo):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(info)
