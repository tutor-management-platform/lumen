from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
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


# GIVEN an expiry time without a time zone
# WHEN a connection is created with it
# THEN the time is refused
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
    # GIVEN a connection with tokens
    # WHEN the tokens are renewed
    # THEN it has the new tokens and the new expiry
    def test_replaces_the_access_token(self, connection):
        expires = utcnow() + timedelta(hours=2)

        connection.renew_tokens("new-access", "new-refresh", expires)

        assert connection.access_token == "new-access"
        assert connection.refresh_token == "new-refresh"
        assert connection.token_expires_at == expires

    # GIVEN a connection with a refresh token
    # WHEN the tokens are renewed without a new refresh token
    # THEN the old refresh token stays
    def test_keeps_the_refresh_token_google_withheld(self, connection):
        connection.renew_tokens("new-access", None, utcnow() + timedelta(hours=2))

        assert connection.refresh_token == "refresh"

    # GIVEN a connection with scopes
    # WHEN the tokens are renewed without a list of scopes
    # THEN the scopes stay
    def test_keeps_the_scope_when_none_is_given(self, connection):
        connection.renew_tokens("new-access", None, None)

        assert connection.scope == "openid email profile"

    # GIVEN a connection with three scopes
    # WHEN the tokens are renewed with only two of them
    # THEN the third scope is dropped
    def test_narrows_the_scope_to_what_google_still_grants(self, connection):
        connection.renew_tokens("new-access", None, None, scope="openid email")

        assert connection.scope == "openid email"

    # GIVEN a connection without the Meet scope
    # WHEN the tokens are renewed with the Meet scope in the list
    # THEN the connection does not get this scope
    def test_does_not_widen_the_scope(self, connection):
        connection.renew_tokens(
            "new-access", None, None, scope=f"openid email profile {MEET_SCOPE}"
        )

        assert not connection.has_scope(MEET_SCOPE)

    # GIVEN a connection whose tokens were forgotten
    # WHEN the tokens are renewed with a list of scopes
    # THEN the connection still has no scopes
    def test_leaves_a_forgotten_scope_forgotten(self, connection):
        connection.clear_tokens()

        connection.renew_tokens("new-access", None, None, scope="openid email profile")

        assert connection.scope is None

    # GIVEN a connection that was changed long ago
    # WHEN its tokens are renewed
    # THEN it has a new time of the last change
    def test_bumps_the_update_timestamp(self, connection):
        before = connection.updated_at = PAST

        connection.renew_tokens("new-access", None, None)

        assert connection.updated_at > before


class TestGrantTokens:
    # GIVEN a connection without the Meet scope
    # WHEN Google grants the requested Meet scope
    # THEN the connection has the new scope next to the old ones, and the new tokens
    def test_adds_the_requested_scopes_google_granted(self, connection):
        connection.grant_tokens(
            "new-access", "new-refresh", None, f"openid email profile {MEET_SCOPE}", MEET_SCOPE
        )

        assert connection.has_scopes(["openid", "email", "profile", MEET_SCOPE])
        assert connection.access_token == "new-access"
        assert connection.refresh_token == "new-refresh"

    # GIVEN a requested Meet scope
    # WHEN Google answers without this scope
    # THEN the connection does not get it
    def test_skips_a_requested_scope_google_did_not_grant(self, connection):
        connection.grant_tokens("new-access", None, None, "openid email profile", MEET_SCOPE)

        assert not connection.has_scope(MEET_SCOPE)

    # GIVEN a consent without the calendar scope
    # WHEN Google answers with the calendar scope as well
    # THEN the connection does not get it
    def test_skips_a_granted_scope_nobody_requested(self, connection):
        connection.grant_tokens(
            "new-access", None, None, f"openid email profile {CALENDAR_SCOPE}", "openid"
        )

        assert not connection.has_scope(CALENDAR_SCOPE)

    # GIVEN a connection with the email and profile scopes
    # WHEN Google grants Meet and no longer lists these two
    # THEN both are dropped from the connection
    def test_drops_a_stored_scope_google_no_longer_grants(self, connection):
        connection.grant_tokens("new-access", None, None, f"openid {MEET_SCOPE}", MEET_SCOPE)

        assert connection.scope == f"openid {MEET_SCOPE}"

    # GIVEN a requested Meet scope
    # WHEN Google answers without a list of scopes
    # THEN the requested scope counts as granted
    def test_trusts_the_request_when_google_omits_the_scope(self, connection):
        connection.grant_tokens("new-access", None, None, None, MEET_SCOPE)

        assert connection.has_scope(MEET_SCOPE)


class TestDropScopes:
    # GIVEN a connection with the Meet and the calendar scopes
    # WHEN the Meet scope is dropped
    # THEN the other scopes stay
    def test_forgets_the_given_scopes(self, connection):
        connection.scope = f"openid email {MEET_SCOPE} {CALENDAR_SCOPE}"

        connection.drop_scopes([MEET_SCOPE])

        assert connection.scope == f"openid email {CALENDAR_SCOPE}"

    # GIVEN a connection with three scopes
    # WHEN all of them are dropped
    # THEN the connection has no scopes
    def test_leaves_no_scope_when_everything_is_dropped(self, connection):
        connection.drop_scopes(["openid", "email", "profile"])

        assert connection.scope is None


class TestClearTokens:
    # GIVEN a connection with tokens
    # WHEN its tokens are forgotten
    # THEN the tokens, the expiry and the scopes are empty
    def test_forgets_tokens_expiry_and_scope(self, connection):
        connection.clear_tokens()

        assert connection.access_token is None
        assert connection.refresh_token is None
        assert connection.token_expires_at is None
        assert connection.scope is None


# GIVEN two copies of one connection with different accounts and one more connection
# WHEN they are compared
# THEN the copies are equal and have the same hash, and the other connection is different
def test_connections_compare_and_hash_by_id_only(connection):
    same = connection.model_copy(update={"provider_user_id": "other"})
    other = OAuthConnection(
        user_id=UserId(uuid4()), provider=OAuthProvider.GOOGLE, provider_user_id="google-sub-1"
    )

    assert connection == same
    assert hash(connection) == hash(same)
    assert connection != other
    assert connection != "not-a-connection"


# GIVEN a connection with some scopes or none
# WHEN it is asked whether it has the wanted scopes
# THEN the answer is yes only when each of them was granted in full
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
