from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from lumen.core.errors import AuthenticationError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import TokenExpiredError
from lumen.identity.infrastructure.security import PyJWTService
from lumen.shared.domain.ids import UserId

SECRET = "a-test-secret-that-is-long-enough-for-hs256"


@pytest.fixture
def tokens() -> PyJWTService:
    return PyJWTService(SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=15))


@pytest.fixture
def user_id() -> UserId:
    return UserId(uuid4())


def decode(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"])


class TestAccessToken:
    def test_carries_the_claims_the_java_backend_issued(self, tokens, user_id):
        claims = decode(tokens.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR))

        assert claims["sub"] == str(user_id)
        assert claims["email"] == "tutor@lumen.io"
        assert claims["role"] == "TUTOR"
        assert claims["type"] == "access"

    def test_expires_after_the_configured_window(self, tokens, user_id):
        claims = decode(tokens.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR))

        assert claims["exp"] - claims["iat"] == timedelta(minutes=15).total_seconds()

    def test_round_trips_the_user_and_role(self, tokens, user_id):
        token = tokens.create_access_token(user_id, "tutor@lumen.io", Role.STUDENT)

        validated = tokens.decode_access_token(token)

        assert validated.user_id == user_id
        assert validated.role == Role.STUDENT


class TestRefreshToken:
    def test_carries_the_user_and_the_token_version(self, tokens, user_id):
        claims = decode(tokens.create_refresh_token(user_id, 3))

        assert claims["sub"] == str(user_id)
        assert claims["type"] == "refresh"
        assert claims["ver"] == 3

    def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
        validated = tokens.decode_refresh_token(tokens.create_refresh_token(user_id, 3))

        assert validated.user_id == user_id
        assert validated.token_version == 3

    def test_reads_a_token_issued_without_a_version_as_version_zero(self, tokens, user_id):
        legacy = jwt.encode(
            {
                "sub": str(user_id),
                "type": "refresh",
                "exp": datetime.now(UTC) + timedelta(days=7),
            },
            SECRET,
            algorithm="HS256",
        )

        assert tokens.decode_refresh_token(legacy).token_version == 0

    def test_expires_after_the_configured_window(self, tokens, user_id):
        claims = decode(tokens.create_refresh_token(user_id, 0))

        assert claims["exp"] - claims["iat"] == timedelta(days=7).total_seconds()


class TestPasswordResetToken:
    def test_carries_the_user_and_the_token_version(self, tokens, user_id):
        claims = decode(tokens.create_password_reset_token(user_id, 2))

        assert claims["sub"] == str(user_id)
        assert claims["type"] == "password_reset"
        assert claims["ver"] == 2

    def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
        validated = tokens.decode_password_reset_token(
            tokens.create_password_reset_token(user_id, 2)
        )

        assert validated.user_id == user_id
        assert validated.token_version == 2

    def test_expires_after_the_configured_window(self, user_id):
        tokens = PyJWTService(
            SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=30)
        )

        claims = decode(tokens.create_password_reset_token(user_id, 0))

        assert claims["exp"] - claims["iat"] == timedelta(minutes=30).total_seconds()

    def test_rejects_an_expired_link(self, tokens, user_id):
        expired = PyJWTService(
            SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=-1)
        )

        with pytest.raises(TokenExpiredError):
            tokens.decode_password_reset_token(expired.create_password_reset_token(user_id, 0))

    def test_rejects_a_token_without_a_version(self, tokens, user_id):
        forged = jwt.encode(
            {
                "sub": str(user_id),
                "type": "password_reset",
                "exp": datetime.now(UTC) + timedelta(minutes=5),
            },
            SECRET,
            algorithm="HS256",
        )

        with pytest.raises(AuthenticationError, match="Invalid token"):
            tokens.decode_password_reset_token(forged)

    def test_is_refused_as_an_access_or_refresh_token(self, tokens, user_id):
        reset = tokens.create_password_reset_token(user_id, 0)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_access_token(reset)
        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_refresh_token(reset)

    def test_refuses_access_and_refresh_tokens(self, tokens, user_id):
        access = tokens.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
        refresh = tokens.create_refresh_token(user_id, 0)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_password_reset_token(access)
        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_password_reset_token(refresh)


class TestValidation:
    def test_rejects_a_refresh_token_used_as_an_access_token(self, tokens, user_id):
        refresh = tokens.create_refresh_token(user_id, 0)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_access_token(refresh)

    def test_rejects_an_access_token_used_as_a_refresh_token(self, tokens, user_id):
        access = tokens.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.decode_refresh_token(access)

    def test_rejects_a_token_signed_with_another_secret(self, tokens, user_id):
        forged = PyJWTService(
            "another-secret-that-is-also-long-enough",
            timedelta(minutes=15),
            timedelta(days=7),
            timedelta(minutes=15),
        )

        with pytest.raises(AuthenticationError):
            tokens.decode_access_token(
                forged.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
            )

    def test_rejects_an_unsigned_token(self, tokens, user_id):
        unsigned = jwt.encode({"sub": str(user_id), "type": "access"}, key="", algorithm="none")

        with pytest.raises(AuthenticationError):
            tokens.decode_access_token(unsigned)

    def test_rejects_an_expired_token(self, user_id):
        expired = PyJWTService(
            SECRET, timedelta(minutes=-1), timedelta(days=7), timedelta(minutes=15)
        )

        with pytest.raises(TokenExpiredError, match="expired"):
            PyJWTService(
                SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=15)
            ).decode_access_token(
                expired.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
            )

    def test_tells_an_expired_token_apart_from_a_broken_one(self, tokens, user_id):
        expired = PyJWTService(
            SECRET, timedelta(minutes=-1), timedelta(days=7), timedelta(minutes=15)
        )

        with pytest.raises(AuthenticationError) as broken:
            tokens.decode_access_token("not.a.token")
        with pytest.raises(TokenExpiredError) as stale:
            tokens.decode_access_token(
                expired.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
            )

        assert not isinstance(broken.value, TokenExpiredError)
        assert str(broken.value) != str(stale.value)

    @pytest.mark.parametrize("token", ["", "not.a.token", "a.b.c"])
    def test_rejects_a_malformed_token(self, tokens, token):
        with pytest.raises(AuthenticationError):
            tokens.decode_access_token(token)

    def test_rejects_an_unknown_role(self, tokens, user_id):
        forged = jwt.encode(
            {
                "sub": str(user_id),
                "role": "ADMIN",
                "type": "access",
                "exp": datetime.now(UTC) + timedelta(minutes=5),
            },
            SECRET,
            algorithm="HS256",
        )

        with pytest.raises(AuthenticationError):
            tokens.decode_access_token(forged)

    def test_rejects_a_subject_that_is_not_a_uuid(self, tokens):
        forged = jwt.encode(
            {
                "sub": "not-a-uuid",
                "role": "TUTOR",
                "type": "access",
                "exp": datetime.now(UTC) + timedelta(minutes=5),
            },
            SECRET,
            algorithm="HS256",
        )

        with pytest.raises(AuthenticationError):
            tokens.decode_access_token(forged)
