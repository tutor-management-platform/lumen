from datetime import timedelta
from uuid import uuid4

import pytest

from lumen.identity.application.dto.integration import IntegrationPermissionsChanged
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.application.usecases.integrations import LinkProviderAccountUseCase
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.domain.exceptions import OAuthAccountConflictError
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"
MEET = f"openid email profile {MEET_SCOPE}"


@pytest.fixture
def info() -> OAuthUserInfo:
    return OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        email="ada.work@gmail.com",
        access_token="meet-access",
        refresh_token="meet-refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope=MEET,
    )


@pytest.fixture
def use_case(uow, oauth_connection_repo, outbox) -> LinkProviderAccountUseCase:
    return LinkProviderAccountUseCase(uow, oauth_connection_repo, outbox)


@pytest.fixture
def own_connection(oauth_connection_repo, user) -> OAuthConnection:
    connection = OAuthConnection(
        user_id=user.id,
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        access_token="login-access",
        refresh_token="first-consent-refresh",
        scope="openid email profile",
    )
    oauth_connection_repo.get_by_provider_user_id.return_value = connection
    return connection


class TestFirstConnection:
    async def test_links_the_account_with_only_the_requested_scopes_google_granted(
        self, use_case, oauth_connection_repo, uow, user, info
    ):
        await use_case(user.id, info.model_copy(update={"scope": f"{MEET} {CALENDAR_SCOPE}"}), MEET)

        created = oauth_connection_repo.create.await_args.args[0]
        assert (
            created.user_id,
            created.provider_user_id,
            created.provider_account_email,
            created.refresh_token,
            created.scope,
        ) == (user.id, "google-sub-1", "ada.work@gmail.com", "meet-refresh", MEET)
        uow.commit.assert_awaited_once()


class TestReconnection:
    async def test_merges_the_new_grant_into_the_stored_scopes(
        self, use_case, own_connection, oauth_connection_repo, uow, user, info
    ):
        own_connection.scope = f"openid email profile {CALENDAR_SCOPE}"

        await use_case(user.id, info.model_copy(update={"scope": f"{MEET} {CALENDAR_SCOPE}"}), MEET)

        oauth_connection_repo.update.assert_awaited_once_with(own_connection)
        oauth_connection_repo.create.assert_not_awaited()
        assert own_connection.access_token == "meet-access"
        assert own_connection.scope == f"openid email profile {CALENDAR_SCOPE} {MEET_SCOPE}"
        uow.commit.assert_awaited_once()


class TestPermissionsChanged:
    @pytest.mark.parametrize("linked_before", [False, True], ids=["first", "reconnection"])
    async def test_announces_the_changed_permissions(
        self, use_case, oauth_connection_repo, outbox, user, info, request, linked_before
    ):
        if linked_before:
            request.getfixturevalue("own_connection")

        await use_case(user.id, info, MEET)

        outbox.enqueue.assert_awaited_once_with(
            user.id, IntegrationPermissionsChanged(provider=OAuthProvider.GOOGLE)
        )


class TestConflicts:
    async def test_refuses_a_google_account_of_another_user(
        self, use_case, own_connection, oauth_connection_repo, outbox, uow, info
    ):
        with pytest.raises(OAuthAccountConflictError):
            await use_case(UserId(uuid4()), info, MEET)

        oauth_connection_repo.update.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_refuses_a_second_google_account(
        self, use_case, oauth_connection_repo, uow, user, info
    ):
        oauth_connection_repo.get_by_user_id.return_value = OAuthConnection(
            user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="google-sub-2"
        )

        with pytest.raises(OAuthAccountConflictError):
            await use_case(user.id, info, MEET)

        oauth_connection_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()
