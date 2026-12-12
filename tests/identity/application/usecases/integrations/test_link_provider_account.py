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
    async def test_links_the_google_account_to_the_user(
        self, use_case, oauth_connection_repo, uow, user, info
    ):
        await use_case(user.id, info, MEET)

        created = oauth_connection_repo.create.await_args.args[0]
        assert created.user_id == user.id
        assert created.provider_user_id == "google-sub-1"
        assert created.provider_account_email == "ada.work@gmail.com"
        assert created.refresh_token == "meet-refresh"
        assert created.has_scope(MEET_SCOPE)
        uow.commit.assert_awaited_once()

    async def test_enables_only_what_was_asked_for(
        self, use_case, oauth_connection_repo, user, info
    ):
        granted_earlier = info.model_copy(update={"scope": f"{MEET} {CALENDAR_SCOPE}"})

        await use_case(user.id, granted_earlier, MEET)

        created = oauth_connection_repo.create.await_args.args[0]
        assert not created.has_scope(CALENDAR_SCOPE)

    async def test_enables_nothing_the_tutor_unticked_on_the_consent_screen(
        self, use_case, oauth_connection_repo, user, info
    ):
        await use_case(user.id, info.model_copy(update={"scope": "openid email profile"}), MEET)

        created = oauth_connection_repo.create.await_args.args[0]
        assert not created.has_scope(MEET_SCOPE)


class TestReconnection:
    async def test_stores_the_new_grant(
        self, use_case, own_connection, oauth_connection_repo, uow, user, info
    ):
        await use_case(user.id, info, MEET)

        oauth_connection_repo.update.assert_awaited_once_with(own_connection)
        oauth_connection_repo.create.assert_not_awaited()
        assert own_connection.access_token == "meet-access"
        assert own_connection.scope == MEET
        uow.commit.assert_awaited_once()

    async def test_keeps_the_refresh_token_when_google_sends_none(
        self, use_case, own_connection, user, info
    ):
        await use_case(user.id, info.model_copy(update={"refresh_token": None}), MEET)

        assert own_connection.refresh_token == "first-consent-refresh"

    async def test_keeps_a_permission_enabled_earlier(self, use_case, own_connection, user, info):
        own_connection.scope = f"openid email profile {CALENDAR_SCOPE}"

        await use_case(user.id, info.model_copy(update={"scope": f"{MEET} {CALENDAR_SCOPE}"}), MEET)

        assert own_connection.has_scopes([MEET_SCOPE, CALENDAR_SCOPE])

    async def test_does_not_bring_back_a_permission_the_tutor_turned_off(
        self, use_case, own_connection, user, info
    ):
        await use_case(user.id, info.model_copy(update={"scope": f"{MEET} {CALENDAR_SCOPE}"}), MEET)

        assert not own_connection.has_scope(CALENDAR_SCOPE)


class TestPermissionsChanged:
    async def test_announces_a_first_connection(self, use_case, outbox, user, info):
        await use_case(user.id, info, MEET)

        outbox.enqueue.assert_awaited_once_with(
            user.id, IntegrationPermissionsChanged(provider=OAuthProvider.GOOGLE)
        )

    async def test_announces_a_reconnection(self, use_case, own_connection, outbox, user, info):
        await use_case(user.id, info, MEET)

        outbox.enqueue.assert_awaited_once_with(
            user.id, IntegrationPermissionsChanged(provider=OAuthProvider.GOOGLE)
        )

    async def test_announces_nothing_on_a_conflict(self, use_case, own_connection, outbox, info):
        with pytest.raises(OAuthAccountConflictError):
            await use_case(UserId(uuid4()), info, MEET)

        outbox.enqueue.assert_not_awaited()


class TestConflicts:
    async def test_refuses_a_google_account_of_another_user(
        self, use_case, own_connection, oauth_connection_repo, uow, info
    ):
        with pytest.raises(OAuthAccountConflictError):
            await use_case(UserId(uuid4()), info, MEET)

        oauth_connection_repo.update.assert_not_awaited()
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
