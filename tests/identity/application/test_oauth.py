from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.google import GoogleClient
from lumen.identity.application.auth import TokenPair
from lumen.identity.application.oauth import OAuthLoginUseCase, OAuthUserInfo
from lumen.identity.domain.exceptions import RoleRequiredError, UserDeactivatedError
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.user import Role, TutorProfile
from lumen.shared.domain.mixins import utcnow

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


@pytest.fixture
def user_repo(user_repo):
    user_repo.exists_by_email.return_value = False
    user_repo.get_by_email.return_value = None
    return user_repo


@pytest.fixture
def google() -> AsyncMock:
    client = AsyncMock(spec=GoogleClient)
    client.download_photo.return_value = (b"png-bytes", "image/png")
    return client


@pytest.fixture
def use_case(
    uow,
    user_repo,
    oauth_connection_repo,
    tutor_profile_repo,
    token_service,
    file_storage,
    google,
) -> OAuthLoginUseCase:
    return OAuthLoginUseCase(
        uow,
        user_repo,
        oauth_connection_repo,
        tutor_profile_repo,
        token_service,
        file_storage,
        google,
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

    async def test_copies_the_provider_photo_into_storage(
        self, use_case, info, user_repo, file_storage, google
    ):
        await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        google.download_photo.assert_awaited_once_with("https://lh3.googleusercontent.com/ada")
        assert created.avatar_key.startswith(f"avatars/{created.id}/")
        assert created.avatar_key.endswith(".png")
        assert file_storage.stored[created.avatar_key].content_type == "image/png"

    async def test_imports_the_photo_only_after_the_account_is_saved(
        self, use_case, info, uow, google
    ):
        def download(url):
            uow.commit.assert_awaited_once()
            return b"png-bytes", "image/png"

        google.download_photo.side_effect = download

        await use_case(info, Role.TUTOR)

        assert uow.commit.await_count == 2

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

    async def test_skips_the_fetch_when_the_provider_has_no_photo(
        self, use_case, info, user_repo, google
    ):
        await use_case(info.model_copy(update={"photo_url": None}), Role.TUTOR)

        google.download_photo.assert_not_awaited()
        assert user_repo.create.await_args.args[0].avatar_key is None

    async def test_falls_back_to_the_email_when_google_sends_no_name(
        self, use_case, info, user_repo
    ):
        await use_case(info.model_copy(update={"full_name": None}), Role.TUTOR)

        assert user_repo.create.await_args.args[0].full_name == "tutor@lumen.io"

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
    async def test_links_google_to_the_existing_account_without_changing_it(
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
        assert (user.password_hash, user.full_name, user.avatar_key) == (
            "hashed",
            "Ada Lovelace",
            None,
        )
        tutor_profile_repo.create.assert_not_awaited()
        google.download_photo.assert_not_awaited()
        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )

    async def test_keeps_the_existing_role_when_another_is_chosen(
        self, use_case, info, user_repo, make_user
    ):
        student = make_user(role=Role.STUDENT)
        user_repo.get_by_email.return_value = student

        await use_case(info, Role.TUTOR)

        assert student.role is Role.STUDENT
        user_repo.create.assert_not_awaited()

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
        user_repo.update.assert_awaited_once_with(user)
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)

    async def test_forgets_a_permission_google_no_longer_grants(
        self, use_case, info, existing_connection
    ):
        existing_connection.scope = f"openid email profile {MEET_SCOPE}"

        await use_case(info)

        assert existing_connection.scope == "openid email profile"

    async def test_follows_the_email_when_it_changed_at_google(
        self, use_case, info, existing_connection, user
    ):
        await use_case(info.model_copy(update={"email": "new@lumen.io"}))

        assert existing_connection.provider_account_email == "new@lumen.io"
        assert user.email == "tutor@lumen.io"

    async def test_refuses_a_connection_whose_user_is_gone(self, use_case, info, user_repo):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(info)
