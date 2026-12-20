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

        assert {key: claims[key] for key in ("sub", "email", "role", "type")} == {
            "sub": str(user_id),
            "email": "tutor@lumen.io",
            "role": "TUTOR",
            "type": "access",
        }

    def test_round_trips_the_user_and_role(self, tokens, user_id):
        token = tokens.create_access_token(user_id, "tutor@lumen.io", Role.STUDENT)

        validated = tokens.decode_access_token(token)

        assert (validated.user_id, validated.role) == (user_id, Role.STUDENT)


class TestRefreshToken:
    def test_carries_the_user_and_the_token_version(self, tokens, user_id):
        claims = decode(tokens.create_refresh_token(user_id, 3))

        assert {key: claims[key] for key in ("sub", "type", "ver")} == {
            "sub": str(user_id),
            "type": "refresh",
            "ver": 3,
        }

    def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
        validated = tokens.decode_refresh_token(tokens.create_refresh_token(user_id, 3))

        assert (validated.user_id, validated.token_version) == (user_id, 3)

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


class TestPasswordResetToken:
    def test_carries_the_user_and_the_token_version(self, tokens, user_id):
        claims = decode(tokens.create_password_reset_token(user_id, 2))

        assert {key: claims[key] for key in ("sub", "type", "ver")} == {
            "sub": str(user_id),
            "type": "password_reset",
            "ver": 2,
        }

    def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
        validated = tokens.decode_password_reset_token(
            tokens.create_password_reset_token(user_id, 2)
        )

        assert (validated.user_id, validated.token_version) == (user_id, 2)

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


ISSUERS = {
    "access": lambda tokens, user_id: tokens.create_access_token(user_id, "a@lumen.io", Role.TUTOR),
    "refresh": lambda tokens, user_id: tokens.create_refresh_token(user_id, 0),
    "reset": lambda tokens, user_id: tokens.create_password_reset_token(user_id, 0),
}
DECODERS = {
    "access": PyJWTService.decode_access_token,
    "refresh": PyJWTService.decode_refresh_token,
    "reset": PyJWTService.decode_password_reset_token,
}


@pytest.mark.parametrize(
    ("issued", "window"),
    [
        ("access", timedelta(minutes=15)),
        ("refresh", timedelta(days=7)),
        ("reset", timedelta(minutes=30)),
    ],
    ids=["access", "refresh", "reset"],
)
def test_expires_after_its_configured_window(user_id, issued, window):
    tokens = PyJWTService(SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=30))

    claims = decode(ISSUERS[issued](tokens, user_id))

    assert claims["exp"] - claims["iat"] == window.total_seconds()


@pytest.mark.parametrize(
    ("issued", "decoded"),
    [(issued, decoded) for issued in ISSUERS for decoded in DECODERS if issued != decoded],
    ids=lambda kind: kind,
)
def test_refuses_a_token_of_another_type(tokens, user_id, issued, decoded):
    with pytest.raises(AuthenticationError, match="Invalid token type"):
        DECODERS[decoded](tokens, ISSUERS[issued](tokens, user_id))


class TestValidation:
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

    @pytest.mark.parametrize("token", ["", "a.b.c"], ids=["empty", "three-garbage-parts"])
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
