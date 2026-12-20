from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

PAST = datetime(2020, 1, 1, tzinfo=UTC)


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


def test_rejects_a_naive_expiry(user):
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
        before = connection.updated_at = PAST

        connection.renew_tokens("new-access", None, None)

        assert connection.updated_at > before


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


def test_connections_compare_and_hash_by_id_only(connection):
    same = connection.model_copy(update={"provider_user_id": "other"})
    other = OAuthConnection(
        user_id=UserId(uuid4()), provider=OAuthProvider.GOOGLE, provider_user_id="google-sub-1"
    )

    assert connection == same
    assert hash(connection) == hash(same)
    assert connection != other
    assert connection != "not-a-connection"


@pytest.mark.parametrize(
    ("scope", "wanted", "granted"),
    [
        (f"openid email {MEET_SCOPE}", [MEET_SCOPE], True),
        ("openid email profile", [MEET_SCOPE], False),
        (f"{MEET_SCOPE}.extra", [MEET_SCOPE], False),
        (None, [MEET_SCOPE], False),
        ("openid email profile", ["openid", "email"], True),
        ("openid email profile", ["openid", MEET_SCOPE], False),
    ],
    ids=[
        "granted",
        "not-granted",
        "prefix-only",
        "no-recorded-grant",
        "all-of-several",
        "one-of-several-missing",
    ],
)
def test_has_scopes_only_when_every_whole_scope_was_granted(connection, scope, wanted, granted):
    connection.scope = scope

    assert connection.has_scopes(wanted) is granted
