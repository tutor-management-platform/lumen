from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError, ResourceNotFoundError, StorageUnavailableError
from lumen.core.google import GoogleClient
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.application.usecases.auth import OAuthLoginUseCase
from lumen.identity.domain.entities import OAuthConnection, TutorProfile
from lumen.identity.domain.enums import OAuthProvider, Role
from lumen.identity.domain.exceptions import RoleRequiredError, UserDeactivatedError
from lumen.shared.domain.mixins import utcnow

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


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
    async def test_returns_both_tokens(self, use_case, info):
        tokens = await use_case(info, Role.TUTOR)

        assert tokens.access_token == "access-token"
        assert tokens.refresh_token == "refresh-token"

    async def test_creates_the_account_from_the_provider_profile(self, use_case, info, user_repo):
        await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        assert created.email == "tutor@lumen.io"
        assert created.full_name == "Ada Lovelace"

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

    async def test_creates_the_account_without_a_photo_it_could_not_fetch(
        self, use_case, info, user_repo, google
    ):
        google.download_photo.side_effect = ExternalServiceError("Google is unreachable")

        await use_case(info, Role.TUTOR)

        assert user_repo.create.await_args.args[0].avatar_key is None

    @pytest.mark.parametrize(
        "photo",
        [(b"<html>", "text/html"), (b"", "image/png"), (b"x" * (5 * 1024 * 1024 + 1), "image/png")],
    )
    async def test_creates_the_account_without_a_photo_it_cannot_accept(
        self, use_case, info, user_repo, google, file_storage, photo
    ):
        google.download_photo.return_value = photo

        await use_case(info, Role.TUTOR)

        assert user_repo.create.await_args.args[0].avatar_key is None
        assert file_storage.stored == {}

    async def test_creates_the_account_when_storage_is_down(
        self, use_case, info, user_repo, file_storage, monkeypatch
    ):
        monkeypatch.setattr(
            file_storage, "put_object", AsyncMock(side_effect=StorageUnavailableError("down"))
        )

        await use_case(info, Role.TUTOR)

        assert user_repo.create.await_args.args[0].avatar_key is None

    async def test_skips_the_fetch_when_the_provider_has_no_photo(
        self, use_case, info, user_repo, google
    ):
        await use_case(info.model_copy(update={"photo_url": None}), Role.TUTOR)

        google.download_photo.assert_not_awaited()
        assert user_repo.create.await_args.args[0].avatar_key is None

    async def test_creates_a_tutor_with_a_tutor_profile(
        self, use_case, info, user_repo, tutor_profile_repo
    ):
        await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        assert created.role is Role.TUTOR
        profile = tutor_profile_repo.create.await_args.args[0]
        assert isinstance(profile, TutorProfile)
        assert profile.user_id == created.id

    async def test_creates_a_student_without_a_tutor_profile(
        self, use_case, info, user_repo, tutor_profile_repo
    ):
        await use_case(info, Role.STUDENT)

        assert user_repo.create.await_args.args[0].role is Role.STUDENT
        tutor_profile_repo.create.assert_not_awaited()

    async def test_signs_the_tokens_for_the_chosen_role(
        self, use_case, info, user_repo, token_service
    ):
        await use_case(info, Role.STUDENT)

        created = user_repo.create.await_args.args[0]
        token_service.create_access_token.assert_called_once_with(
            created.id, "tutor@lumen.io", Role.STUDENT
        )

    async def test_leaves_the_account_without_a_password(self, use_case, info, user_repo):
        await use_case(info, Role.TUTOR)

        created = user_repo.create.await_args.args[0]
        assert created.password_hash is None
        assert not created.has_password

    async def test_falls_back_to_the_email_when_google_sends_no_name(
        self, use_case, info, user_repo
    ):
        await use_case(info.model_copy(update={"full_name": None}), Role.TUTOR)

        assert user_repo.create.await_args.args[0].full_name == "tutor@lumen.io"

    async def test_records_the_connection(self, use_case, info, oauth_connection_repo, user_repo):
        await use_case(info, Role.TUTOR)

        connection = oauth_connection_repo.create.await_args.args[0]
        assert connection.user_id == user_repo.create.await_args.args[0].id
        assert connection.provider is OAuthProvider.GOOGLE
        assert connection.provider_user_id == "google-sub-1"
        assert connection.provider_account_email == "tutor@lumen.io"
        assert connection.access_token == "google-access"
        assert connection.refresh_token == "google-refresh"
        assert connection.scope == "openid email profile"


class TestFirstEverLoginWithoutARole:
    async def test_asks_for_a_role(self, use_case, info):
        with pytest.raises(RoleRequiredError):
            await use_case(info)

    async def test_creates_nothing(
        self, use_case, info, user_repo, tutor_profile_repo, oauth_connection_repo, uow
    ):
        with pytest.raises(RoleRequiredError):
            await use_case(info)

        user_repo.create.assert_not_awaited()
        tutor_profile_repo.create.assert_not_awaited()
        oauth_connection_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_issues_no_tokens(self, use_case, info, token_service):
        with pytest.raises(RoleRequiredError):
            await use_case(info)

        token_service.create_access_token.assert_not_called()


class TestLinkingAnExistingAccount:
    async def test_links_rather_than_creating_a_second_account(
        self, use_case, info, user_repo, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        user_repo.create.assert_not_awaited()
        assert user_repo.update.await_args.args[0] is user

    async def test_points_the_connection_at_the_account_found(
        self, use_case, info, user_repo, oauth_connection_repo, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        assert oauth_connection_repo.create.await_args.args[0].user_id == user.id

    async def test_keeps_the_password_that_account_already_had(
        self, use_case, info, user_repo, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        assert user.password_hash == "hashed"

    async def test_keeps_the_role_that_account_already_had(
        self, use_case, info, user_repo, make_user
    ):
        student = make_user(role=Role.STUDENT)
        user_repo.get_by_email.return_value = student

        await use_case(info, Role.TUTOR)

        assert student.role is Role.STUDENT
        user_repo.create.assert_not_awaited()

    async def test_creates_no_tutor_profile_for_an_account_that_exists(
        self, use_case, info, user_repo, tutor_profile_repo, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        tutor_profile_repo.create.assert_not_awaited()

    async def test_leaves_the_stored_profile_fields_alone(self, use_case, info, user_repo, user):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        assert user.full_name == "Ada Lovelace"
        assert user.avatar_key is None

    async def test_does_not_import_the_photo_for_an_account_that_exists(
        self, use_case, info, user_repo, user, google
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        google.download_photo.assert_not_awaited()


class TestReturningUser:
    async def test_signs_in_the_linked_account(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info)

        user_repo.get_by_id.assert_awaited_once_with(user.id)
        user_repo.get_by_email.assert_not_awaited()

    async def test_refreshes_the_stored_tokens(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info)

        assert existing_connection.access_token == "google-access"
        oauth_connection_repo.update.assert_awaited_once_with(existing_connection)

    async def test_keeps_the_refresh_token_google_only_sends_once(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info.model_copy(update={"refresh_token": None}))

        assert existing_connection.refresh_token == "first-consent-refresh"

    async def test_does_not_turn_on_a_permission_the_tutor_turned_off(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        existing_connection.scope = "openid email profile"
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info.model_copy(update={"scope": f"openid email profile {MEET_SCOPE}"}))

        assert not existing_connection.has_scope(MEET_SCOPE)

    async def test_forgets_a_permission_google_no_longer_grants(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        existing_connection.scope = f"openid email profile {MEET_SCOPE}"
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info)

        assert existing_connection.scope == "openid email profile"

    async def test_follows_the_email_when_it_changed_at_google(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info.model_copy(update={"email": "new@lumen.io"}))

        assert existing_connection.provider_account_email == "new@lumen.io"
        assert user.email == "tutor@lumen.io"

    async def test_records_the_login(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection, user
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = user

        await use_case(info)

        assert user.last_login_at is not None
        user_repo.update.assert_awaited_once_with(user)

    async def test_refuses_a_connection_whose_user_is_gone(
        self, use_case, info, oauth_connection_repo, user_repo, existing_connection
    ):
        oauth_connection_repo.get_by_provider_user_id.return_value = existing_connection
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(info)


class TestDeactivatedAccount:
    async def test_refuses_a_deactivated_account(self, use_case, info, user_repo, user):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError, match="deactivated"):
            await use_case(info)

    async def test_issues_no_tokens(self, use_case, info, user_repo, token_service, user):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError):
            await use_case(info)

        token_service.create_access_token.assert_not_called()

    async def test_records_no_login(self, use_case, info, user_repo, user):
        user.deactivate()
        user_repo.get_by_email.return_value = user

        with pytest.raises(UserDeactivatedError):
            await use_case(info)

        assert user.last_login_at is None


class TestTokens:
    async def test_signs_the_pair_for_the_user(
        self, use_case, info, user_repo, token_service, user
    ):
        user_repo.get_by_email.return_value = user

        await use_case(info)

        token_service.create_access_token.assert_called_once_with(
            user.id, "tutor@lumen.io", Role.TUTOR
        )
        token_service.create_refresh_token.assert_called_once_with(user.id, user.token_version)


class TestUserInfo:
    def test_rejects_an_address_google_did_not_verify_as_an_email(self):
        with pytest.raises(ValueError, match="email"):
            OAuthUserInfo(
                provider=OAuthProvider.GOOGLE,
                provider_user_id="google-sub-1",
                email="not-an-email",
            )

    def test_rejects_an_empty_subject(self):
        with pytest.raises(ValueError, match="provider_user_id"):
            OAuthUserInfo(
                provider=OAuthProvider.GOOGLE, provider_user_id="", email="tutor@lumen.io"
            )

    def test_needs_no_tokens(self):
        info = OAuthUserInfo(
            provider=OAuthProvider.GOOGLE,
            provider_user_id="google-sub-1",
            email="tutor@lumen.io",
        )

        assert info.access_token is None
        assert info.full_name is None
