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


class TestUpdateTokens:
    def test_replaces_the_access_token(self, connection):
        expires = utcnow() + timedelta(hours=2)

        connection.update_tokens("new-access", "new-refresh", expires)

        assert connection.access_token == "new-access"
        assert connection.refresh_token == "new-refresh"
        assert connection.token_expires_at == expires

    def test_keeps_the_refresh_token_google_withheld(self, connection):
        connection.update_tokens("new-access", None, utcnow() + timedelta(hours=2))

        assert connection.refresh_token == "refresh"

    def test_keeps_the_scope_when_none_is_given(self, connection):
        connection.update_tokens("new-access", None, None)

        assert connection.scope == "openid email profile"

    def test_replaces_the_scope_when_one_is_given(self, connection):
        connection.update_tokens("new-access", None, None, scope="openid email")

        assert connection.scope == "openid email"

    def test_bumps_the_update_timestamp(self, connection):
        before = connection.updated_at

        connection.update_tokens("new-access", None, None)

        assert connection.updated_at > before

    def test_leaves_the_identity_alone(self, connection):
        identifier = connection.id

        connection.update_tokens("new-access", "new-refresh", None)

        assert connection.id == identifier
        assert connection.provider_user_id == "google-sub-1"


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


MEET_SCOPE = "https://www.googleapis.com/auth/meetings.space.created"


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
