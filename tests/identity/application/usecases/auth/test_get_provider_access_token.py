from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.identity.application.provider_token import ProviderAccessToken, ProviderTokenRefresher
from lumen.identity.application.usecases.auth import GetProviderAccessTokenUseCase
from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.mixins import utcnow

MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
MEET = f"openid email profile {MEET_SCOPE}"


@pytest.fixture
def refreshed() -> ProviderAccessToken:
    return ProviderAccessToken(
        access_token="fresh-access", expires_at=utcnow() + timedelta(hours=1), scope=MEET
    )


@pytest.fixture
def token_refresher(refreshed) -> AsyncMock:
    refresher = AsyncMock(spec=ProviderTokenRefresher)
    refresher.refresh.return_value = refreshed
    return refresher


@pytest.fixture
def make_connection(user):
    def build(**overrides) -> OAuthConnection:
        defaults = {
            "user_id": user.id,
            "provider": OAuthProvider.GOOGLE,
            "provider_user_id": "google-sub-1",
            "access_token": "live-access",
            "refresh_token": "stored-refresh",
            "token_expires_at": utcnow() + timedelta(hours=1),
            "scope": MEET,
        }
        return OAuthConnection(**(defaults | overrides))

    return build


@pytest.fixture
def connected(oauth_connection_repo, make_connection):
    def store(**overrides) -> OAuthConnection:
        connection = make_connection(**overrides)
        oauth_connection_repo.get_by_user_id.return_value = connection
        return connection

    return store


@pytest.fixture
def use_case(oauth_connection_repo, token_refresher) -> GetProviderAccessTokenUseCase:
    return GetProviderAccessTokenUseCase(
        oauth_connection_repo, token_refresher, OAuthProvider.GOOGLE, (MEET_SCOPE,)
    )


class TestWithoutMeetAccess:
    async def test_answers_none_without_a_google_connection(self, use_case, user):
        assert await use_case(user.id) is None

    async def test_answers_none_without_the_meet_scope(self, use_case, connected, user):
        connected(scope="openid email profile")

        assert await use_case(user.id) is None

    async def test_answers_none_without_every_required_scope(
        self, oauth_connection_repo, token_refresher, connected, user
    ):
        connected()
        use_case = GetProviderAccessTokenUseCase(
            oauth_connection_repo,
            token_refresher,
            OAuthProvider.GOOGLE,
            (MEET_SCOPE, "openid", "calendar"),
        )

        assert await use_case(user.id) is None

    async def test_answers_none_when_an_expired_token_cannot_be_refreshed(
        self, use_case, connected, token_refresher, user
    ):
        connected(token_expires_at=utcnow() - timedelta(minutes=5), refresh_token=None)

        assert await use_case(user.id) is None
        token_refresher.refresh.assert_not_awaited()

    async def test_reads_only_the_callers_own_connection(
        self, use_case, oauth_connection_repo, user
    ):
        await use_case(user.id)

        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(user.id, OAuthProvider.GOOGLE)


class TestLiveToken:
    async def test_returns_the_stored_token(self, use_case, connected, user):
        connected()

        assert await use_case(user.id) == "live-access"

    async def test_does_not_call_google(
        self, use_case, connected, token_refresher, oauth_connection_repo, user
    ):
        connected()

        await use_case(user.id)

        token_refresher.refresh.assert_not_awaited()
        oauth_connection_repo.update.assert_not_awaited()


class TestRefresh:
    @pytest.mark.parametrize(
        "expires_in",
        [timedelta(minutes=-5), timedelta(seconds=30)],
        ids=["expired", "expiring-within-a-minute"],
    )
    async def test_refreshes_a_token_that_is_about_to_expire(
        self, use_case, connected, token_refresher, user, expires_in
    ):
        connected(token_expires_at=utcnow() + expires_in)

        assert await use_case(user.id) == "fresh-access"
        token_refresher.refresh.assert_awaited_once_with("stored-refresh")

    async def test_refreshes_a_token_without_a_recorded_expiry(
        self, use_case, connected, token_refresher, user
    ):
        connected(token_expires_at=None)

        assert await use_case(user.id) == "fresh-access"

    async def test_saves_the_refreshed_token(
        self, use_case, connected, oauth_connection_repo, user, refreshed
    ):
        connection = connected(token_expires_at=utcnow() - timedelta(minutes=5))

        await use_case(user.id)

        oauth_connection_repo.update.assert_awaited_once_with(connection)
        assert connection.access_token == "fresh-access"
        assert connection.token_expires_at == refreshed.expires_at
        assert connection.refresh_token == "stored-refresh"

    async def test_saves_a_rotated_refresh_token(
        self, use_case, connected, token_refresher, user, refreshed
    ):
        connection = connected(token_expires_at=utcnow() - timedelta(minutes=5))
        token_refresher.refresh.return_value = refreshed.model_copy(
            update={"refresh_token": "rotated-refresh"}
        )

        await use_case(user.id)

        assert connection.refresh_token == "rotated-refresh"

    async def test_lets_a_google_failure_through_without_saving(
        self, use_case, connected, token_refresher, oauth_connection_repo, user
    ):
        connected(token_expires_at=utcnow() - timedelta(minutes=5))
        token_refresher.refresh.side_effect = ExternalServiceError("answered 400")

        with pytest.raises(ExternalServiceError):
            await use_case(user.id)

        oauth_connection_repo.update.assert_not_awaited()

    async def test_keeps_a_permission_the_tutor_turned_off_turned_off(
        self, use_case, connected, token_refresher, user, refreshed
    ):
        connection = connected(
            token_expires_at=utcnow() - timedelta(minutes=5),
            scope=f"openid email profile {MEET_SCOPE}",
        )
        token_refresher.refresh.return_value = refreshed.model_copy(
            update={"scope": f"{MEET} https://www.googleapis.com/auth/calendar.events"}
        )

        await use_case(user.id)

        assert connection.scope == f"openid email profile {MEET_SCOPE}"


class TestConcurrentRefresh:
    async def test_reads_a_live_token_without_locking(
        self, use_case, connected, oauth_connection_repo, user
    ):
        connected()

        await use_case(user.id)

        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(user.id, OAuthProvider.GOOGLE)

    async def test_locks_the_connection_before_refreshing(
        self, use_case, connected, oauth_connection_repo, user
    ):
        connected(token_expires_at=utcnow() - timedelta(minutes=5))

        await use_case(user.id)

        oauth_connection_repo.get_by_user_id.assert_awaited_with(
            user.id, OAuthProvider.GOOGLE, for_update=True
        )

    async def test_takes_the_token_another_request_refreshed_meanwhile(
        self, use_case, oauth_connection_repo, make_connection, token_refresher, user
    ):
        oauth_connection_repo.get_by_user_id.side_effect = [
            make_connection(token_expires_at=utcnow() - timedelta(minutes=5)),
            make_connection(access_token="refreshed-meanwhile"),
        ]

        assert await use_case(user.id) == "refreshed-meanwhile"
        token_refresher.refresh.assert_not_awaited()

    async def test_answers_none_when_the_grant_vanished_meanwhile(
        self, use_case, oauth_connection_repo, make_connection, token_refresher, user
    ):
        oauth_connection_repo.get_by_user_id.side_effect = [
            make_connection(token_expires_at=utcnow() - timedelta(minutes=5)),
            None,
        ]

        assert await use_case(user.id) is None
        token_refresher.refresh.assert_not_awaited()


class TestOtherProvider:
    async def test_reads_the_connection_of_its_own_provider(
        self, oauth_connection_repo, token_refresher, make_connection, user
    ):
        oauth_connection_repo.get_by_user_id.return_value = make_connection(
            provider=OAuthProvider.ZOOM, scope="user:read:user meeting:write:meeting"
        )
        use_case = GetProviderAccessTokenUseCase(
            oauth_connection_repo, token_refresher, OAuthProvider.ZOOM, ("meeting:write:meeting",)
        )

        assert await use_case(user.id) == "live-access"
        oauth_connection_repo.get_by_user_id.assert_awaited_once_with(user.id, OAuthProvider.ZOOM)


class TestRevokedGrant:
    @pytest.fixture
    def revoked(self, connected, token_refresher):
        token_refresher.refresh.side_effect = InvalidGrantError("Token has been revoked.")
        return connected(token_expires_at=utcnow() - timedelta(minutes=5))

    async def test_answers_none(self, use_case, revoked, user):
        assert await use_case(user.id) is None

    async def test_forgets_the_tokens_and_the_scope(self, use_case, revoked, user):
        await use_case(user.id)

        assert revoked.access_token is None
        assert revoked.refresh_token is None
        assert revoked.token_expires_at is None
        assert revoked.scope is None

    async def test_saves_the_forgotten_grant(self, use_case, revoked, oauth_connection_repo, user):
        await use_case(user.id)

        oauth_connection_repo.update.assert_awaited_once_with(revoked)

    async def test_keeps_the_account_link(self, use_case, revoked, user):
        await use_case(user.id)

        assert revoked.provider_user_id == "google-sub-1"
