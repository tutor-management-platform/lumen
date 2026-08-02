from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest

from lumen.core.errors import AuthenticationError
from lumen.identity.domain.role import Role
from lumen.identity.infrastructure.security import BcryptPasswordHasher, JwtTokenProvider
from lumen.shared.domain.ids import UserId

SECRET = "a-test-secret-that-is-long-enough-for-hs256"


@pytest.fixture
def tokens() -> JwtTokenProvider:
    return JwtTokenProvider(SECRET, timedelta(minutes=15), timedelta(days=7))


@pytest.fixture
def user_id() -> UserId:
    return UserId(uuid4())


def decode(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"])


class TestAccessToken:
    def test_carries_the_claims_the_java_backend_issued(self, tokens, user_id):
        claims = decode(tokens.generate_access_token(user_id, "tutor@lumen.io", Role.TUTOR))

        assert claims["sub"] == str(user_id)
        assert claims["email"] == "tutor@lumen.io"
        assert claims["role"] == "TUTOR"
        assert claims["type"] == "access"

    def test_expires_after_the_configured_window(self, tokens, user_id):
        claims = decode(tokens.generate_access_token(user_id, "tutor@lumen.io", Role.TUTOR))

        assert claims["exp"] - claims["iat"] == timedelta(minutes=15).total_seconds()

    def test_round_trips_the_user_and_role(self, tokens, user_id):
        token = tokens.generate_access_token(user_id, "tutor@lumen.io", Role.STUDENT)

        validated = tokens.validate_access_token(token)

        assert validated.user_id == user_id
        assert validated.role == Role.STUDENT


class TestRefreshToken:
    def test_carries_the_version_used_for_revocation(self, tokens, user_id):
        claims = decode(tokens.generate_refresh_token(user_id, 3))

        assert claims["sub"] == str(user_id)
        assert claims["type"] == "refresh"
        assert claims["ver"] == 3

    def test_round_trips_the_user_and_version(self, tokens, user_id):
        validated = tokens.validate_refresh_token(tokens.generate_refresh_token(user_id, 7))

        assert validated.user_id == user_id
        assert validated.token_version == 7

    def test_expires_after_the_configured_window(self, tokens, user_id):
        claims = decode(tokens.generate_refresh_token(user_id, 0))

        assert claims["exp"] - claims["iat"] == timedelta(days=7).total_seconds()


class TestValidation:
    def test_rejects_a_refresh_token_used_as_an_access_token(self, tokens, user_id):
        refresh = tokens.generate_refresh_token(user_id, 0)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.validate_access_token(refresh)

    def test_rejects_an_access_token_used_as_a_refresh_token(self, tokens, user_id):
        access = tokens.generate_access_token(user_id, "tutor@lumen.io", Role.TUTOR)

        with pytest.raises(AuthenticationError, match="Invalid token type"):
            tokens.validate_refresh_token(access)

    def test_rejects_a_token_signed_with_another_secret(self, tokens, user_id):
        forged = JwtTokenProvider(
            "another-secret-that-is-also-long-enough", timedelta(minutes=15), timedelta(days=7)
        )

        with pytest.raises(AuthenticationError):
            tokens.validate_access_token(
                forged.generate_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
            )

    def test_rejects_an_unsigned_token(self, tokens, user_id):
        unsigned = jwt.encode({"sub": str(user_id), "type": "access"}, key="", algorithm="none")

        with pytest.raises(AuthenticationError):
            tokens.validate_access_token(unsigned)

    def test_rejects_an_expired_token(self, user_id):
        expired = JwtTokenProvider(SECRET, timedelta(minutes=-1), timedelta(days=7))

        with pytest.raises(AuthenticationError):
            JwtTokenProvider(
                SECRET, timedelta(minutes=15), timedelta(days=7)
            ).validate_access_token(
                expired.generate_access_token(user_id, "tutor@lumen.io", Role.TUTOR)
            )

    @pytest.mark.parametrize("token", ["", "not.a.token", "a.b.c"])
    def test_rejects_a_malformed_token(self, tokens, token):
        with pytest.raises(AuthenticationError):
            tokens.validate_access_token(token)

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
            tokens.validate_access_token(forged)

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
            tokens.validate_access_token(forged)


class TestPasswordHasher:
    hasher = BcryptPasswordHasher()

    def test_accepts_the_original_password(self):
        assert self.hasher.matches("s3cret!", self.hasher.hash("s3cret!"))

    def test_rejects_a_wrong_password(self):
        assert not self.hasher.matches("wrong", self.hasher.hash("s3cret!"))

    def test_never_stores_the_password_itself(self):
        assert "s3cret!" not in self.hasher.hash("s3cret!")

    def test_salts_every_hash(self):
        assert self.hasher.hash("s3cret!") != self.hasher.hash("s3cret!")

    def test_produces_a_bcrypt_hash(self):
        assert self.hasher.hash("s3cret!").startswith("$2b$")

    def test_truncates_at_the_bcrypt_limit_as_spring_did(self):
        long_password = "a" * 100

        assert self.hasher.matches("a" * 72, self.hasher.hash(long_password))

    def test_rejects_a_hash_it_did_not_produce(self):
        assert not self.hasher.matches("s3cret!", "not-a-bcrypt-hash")
