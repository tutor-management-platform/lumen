from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow


@pytest.fixture
def connection(user) -> OAuthConnection:
    return OAuthConnection(
        user_id=user.id,
        provider=OAuthProvider.GOOGLE,
        provider_user_id="google-sub-1",
        provider_account_email="tutor@gmail.com",
        access_token="access",
        refresh_token="refresh",
        token_expires_at=utcnow() + timedelta(hours=1),
        scope="openid email profile",
    )


class TestCreation:
    def test_generates_its_own_id(self, user):
        first = OAuthConnection(
            user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="a"
        )
        second = OAuthConnection(
            user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="b"
        )

        assert first.id != second.id

    def test_starts_without_tokens(self, user):
        connection = OAuthConnection(
            user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="a"
        )

        assert connection.access_token is None
        assert connection.refresh_token is None
        assert connection.token_expires_at is None
        assert connection.synced_calendar_id is None

    def test_rejects_an_empty_provider_user_id(self, user):
        with pytest.raises(ValidationError, match="provider_user_id"):
            OAuthConnection(user_id=user.id, provider=OAuthProvider.GOOGLE, provider_user_id="")

    def test_rejects_an_unknown_provider(self, user):
        with pytest.raises(ValidationError, match="provider"):
            OAuthConnection(user_id=user.id, provider="FACEBOOK", provider_user_id="a")

    def test_rejects_a_naive_expiry(self, user):
        with pytest.raises(ValidationError, match="token_expires_at"):
            OAuthConnection(
                user_id=user.id,
                provider=OAuthProvider.GOOGLE,
                provider_user_id="a",
                token_expires_at=datetime(2026, 8, 2, 12, 0),
            )


MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"


class TestRenewTokens:
    def test_replaces_the_access_token(self, connection):
        expires = utcnow() + timedelta(hours=2)

        connection.renew_tokens("new-access", "new-refresh", expires)

        assert connection.access_token == "new-access"
        assert connection.refresh_token == "new-refresh"
        assert connection.token_expires_at == expires

    def test_keeps_the_refresh_token_google_withheld(self, connection):
        connection.renew_tokens("new-access", None, utcnow() + timedelta(hours=2))

        assert connection.refresh_token == "refresh"

    def test_keeps_the_scope_when_none_is_given(self, connection):
        connection.renew_tokens("new-access", None, None)

        assert connection.scope == "openid email profile"

    def test_narrows_the_scope_to_what_google_still_grants(self, connection):
        connection.renew_tokens("new-access", None, None, scope="openid email")

        assert connection.scope == "openid email"

    def test_does_not_widen_the_scope(self, connection):
        connection.renew_tokens(
            "new-access", None, None, scope=f"openid email profile {MEET_SCOPE}"
        )

        assert not connection.has_scope(MEET_SCOPE)

    def test_leaves_a_forgotten_scope_forgotten(self, connection):
        connection.clear_tokens()

        connection.renew_tokens("new-access", None, None, scope="openid email profile")

        assert connection.scope is None

    def test_bumps_the_update_timestamp(self, connection):
        before = connection.updated_at

        connection.renew_tokens("new-access", None, None)

        assert connection.updated_at > before

    def test_leaves_the_identity_alone(self, connection):
        identifier = connection.id

        connection.renew_tokens("new-access", "new-refresh", None)

        assert connection.id == identifier
        assert connection.provider_user_id == "google-sub-1"


class TestGrantTokens:
    def test_adds_the_requested_scopes_google_granted(self, connection):
        connection.grant_tokens(
            "new-access", "new-refresh", None, f"openid email profile {MEET_SCOPE}", MEET_SCOPE
        )

        assert connection.has_scopes(["openid", "email", "profile", MEET_SCOPE])
        assert connection.access_token == "new-access"
        assert connection.refresh_token == "new-refresh"

    def test_skips_a_requested_scope_google_did_not_grant(self, connection):
        connection.grant_tokens("new-access", None, None, "openid email profile", MEET_SCOPE)

        assert not connection.has_scope(MEET_SCOPE)

    def test_skips_a_granted_scope_nobody_requested(self, connection):
        connection.grant_tokens(
            "new-access", None, None, f"openid email profile {CALENDAR_SCOPE}", "openid"
        )

        assert not connection.has_scope(CALENDAR_SCOPE)

    def test_drops_a_stored_scope_google_no_longer_grants(self, connection):
        connection.grant_tokens("new-access", None, None, f"openid {MEET_SCOPE}", MEET_SCOPE)

        assert connection.scope == f"openid {MEET_SCOPE}"

    def test_trusts_the_request_when_google_omits_the_scope(self, connection):
        connection.grant_tokens("new-access", None, None, None, MEET_SCOPE)

        assert connection.has_scope(MEET_SCOPE)


class TestDropScopes:
    def test_forgets_the_given_scopes(self, connection):
        connection.scope = f"openid email {MEET_SCOPE} {CALENDAR_SCOPE}"

        connection.drop_scopes([MEET_SCOPE])

        assert connection.scope == f"openid email {CALENDAR_SCOPE}"

    def test_keeps_the_tokens(self, connection):
        connection.drop_scopes(["openid"])

        assert connection.access_token == "access"
        assert connection.refresh_token == "refresh"

    def test_leaves_no_scope_when_everything_is_dropped(self, connection):
        connection.drop_scopes(["openid", "email", "profile"])

        assert connection.scope is None


class TestClearTokens:
    def test_forgets_tokens_expiry_and_scope(self, connection):
        connection.clear_tokens()

        assert connection.access_token is None
        assert connection.refresh_token is None
        assert connection.token_expires_at is None
        assert connection.scope is None

    def test_keeps_the_account_link(self, connection):
        connection.clear_tokens()

        assert connection.provider_user_id == "google-sub-1"
        assert connection.provider_account_email == "tutor@gmail.com"


class TestIdentity:
    def test_two_connections_with_the_same_id_are_equal(self, connection):
        same = connection.model_copy(update={"provider_user_id": "other"})

        assert connection == same
        assert hash(connection) == hash(same)

    def test_connections_with_different_ids_differ(self, connection, user):
        other = OAuthConnection(
            user_id=UserId(uuid4()), provider=OAuthProvider.GOOGLE, provider_user_id="google-sub-1"
        )

        assert connection != other

    def test_is_not_equal_to_another_type(self, connection):
        assert connection != "not-a-connection"


class TestExpiry:
    def test_accepts_an_expiry_in_the_past(self, user):
        past = datetime(2026, 1, 1, tzinfo=UTC)

        connection = OAuthConnection(
            user_id=user.id,
            provider=OAuthProvider.GOOGLE,
            provider_user_id="a",
            token_expires_at=past,
        )

        assert connection.token_expires_at == past


class TestScope:
    def test_finds_a_granted_scope(self, connection):
        granted = connection.model_copy(update={"scope": f"openid email {MEET_SCOPE}"})

        assert granted.has_scope(MEET_SCOPE)

    def test_misses_a_scope_that_was_not_granted(self, connection):
        assert not connection.has_scope(MEET_SCOPE)

    def test_matches_whole_scopes_only(self, connection):
        longer = connection.model_copy(update={"scope": f"{MEET_SCOPE}.extra"})

        assert not longer.has_scope(MEET_SCOPE)

    def test_has_no_scope_without_a_recorded_grant(self, connection):
        assert not connection.model_copy(update={"scope": None}).has_scope(MEET_SCOPE)

    def test_has_all_of_several_scopes(self, connection):
        assert connection.has_scopes(["openid", "email"])

    def test_misses_one_of_several_scopes(self, connection):
        assert not connection.has_scopes(["openid", MEET_SCOPE])
