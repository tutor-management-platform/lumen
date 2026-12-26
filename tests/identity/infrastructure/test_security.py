import asyncio
import statistics
import time
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from cryptography.fernet import Fernet

from lumen.identity.domain.exceptions import TokenExpiredError
from lumen.identity.domain.user import Role
from lumen.identity.infrastructure import security
from lumen.identity.infrastructure.security import (
    Argon2PasswordHasher,
    FernetTokenEncryptor,
    PyJWTService,
)
from lumen.shared.domain.ids import UserId
from lumen.shared.errors import AuthenticationError, InvalidStateError

SECRET = "a-test-secret-that-is-long-enough-for-hs256"
KEY = "SNdLUf62447iFOPdMpivf3hxftozC0oCTYk7F-sboCI="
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


async def median_seconds(work, runs: int = 5) -> float:
    durations = []
    for _ in range(runs):
        start = time.perf_counter()
        await work()
        durations.append(time.perf_counter() - start)
    return statistics.median(durations)


@pytest.mark.asyncio(loop_scope="function")
class TestArgon2PasswordHasher:
    @pytest.fixture(autouse=True)
    def production_cost(self, monkeypatch):
        monkeypatch.setattr(security, "MEMORY_COST", 19456)
        monkeypatch.setattr(security, "TIME_COST", 2)
        security._dummy_hash.cache_clear()
        yield
        security._dummy_hash.cache_clear()

    @pytest.fixture
    def hasher(self) -> Argon2PasswordHasher:
        return Argon2PasswordHasher()

    class TestPasswordHasher:
        # GIVEN a stored hash of a password
        # WHEN the same password and a wrong one are checked
        # THEN only the same password is accepted
        async def test_accepts_only_the_original_password(self, hasher):
            stored = await hasher.hash("s3cret!")

            assert await hasher.verify("s3cret!", stored)
            assert not await hasher.verify("wrong", stored)

        # GIVEN a password
        # WHEN it is hashed twice
        # THEN both are Argon2id hashes with the recommended parameters, and they differ
        async def test_stores_a_salted_argon2id_hash_with_the_owasp_parameters(self, hasher):
            stored = await hasher.hash("s3cret!")

            assert stored.startswith("$argon2id$v=19$m=19456,t=2,p=1$")
            assert "s3cret!" not in stored
            assert len(stored) <= 255
            assert stored != await hasher.hash("s3cret!")

        # GIVEN a password of 100 characters
        # WHEN it is checked in full and by its first 72 characters
        # THEN only the full password is accepted
        async def test_reads_the_whole_password_past_the_old_bcrypt_limit(self, hasher):
            long_password = "a" * 100
            stored = await hasher.hash(long_password)

            assert not await hasher.verify("a" * 72, stored)
            assert await hasher.verify(long_password, stored)

        # GIVEN a text that is not a hash of this library
        # WHEN a password is checked against it
        # THEN the password is refused, and no error is raised
        async def test_rejects_a_hash_it_did_not_produce(self, hasher):
            assert not await hasher.verify("s3cret!", "not-an-argon2-hash")

        # GIVEN a real check of a password and a fake one for an account that does not exist
        # WHEN the time of both is measured
        # THEN they take about the same time
        async def test_a_doomed_check_costs_the_same_as_a_real_one(self, hasher):
            stored = await hasher.hash("s3cret!")
            await hasher.spend_verify_time("s3cret!")

            real = await median_seconds(lambda: hasher.verify("s3cret!", stored))
            doomed = await median_seconds(lambda: hasher.spend_verify_time("s3cret!"))

            assert 0.5 < doomed / real < 1.5

    class TestKeepsTheEventLoopFree:
        async def ticks_during(self, work) -> int:
            ticks = 0

            async def tick() -> None:
                nonlocal ticks
                while True:
                    await asyncio.sleep(0)
                    ticks += 1

            ticker = asyncio.create_task(tick())
            await asyncio.sleep(0)
            await work()
            ticker.cancel()
            return ticks

        # GIVEN a password hasher and an event loop with another task
        # WHEN a password is hashed and checked
        # THEN the other task keeps running all the time
        async def test_hashes_and_verifies_off_the_event_loop(self, hasher):
            stored = await hasher.hash("s3cret!")

            assert await self.ticks_during(lambda: hasher.hash("s3cret!")) > 100
            assert await self.ticks_during(lambda: hasher.verify("s3cret!", stored)) > 100

        # GIVEN a hash that is computed directly on the event loop
        # WHEN the other task is counted in the same way
        # THEN it does not run at all, so the measure in the test above is valid
        async def test_a_blocking_hash_would_starve_the_loop(self, hasher):
            async def blocking() -> None:
                hasher.hasher.hash("s3cret!")

            assert await self.ticks_during(blocking) == 0


def decode(token: str) -> dict:
    return jwt.decode(token, SECRET, algorithms=["HS256"])


class TestPyJWTService:
    @pytest.fixture
    def tokens(self) -> PyJWTService:
        return PyJWTService(SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=15))

    @pytest.fixture
    def user_id(self) -> UserId:
        return UserId(uuid4())

    class TestAccessToken:
        # GIVEN a user with an address and a role
        # WHEN an access token is created
        # THEN it carries the id, the address, the role and its type
        def test_carries_the_id_the_email_the_role_and_the_type(self, tokens, user_id):
            claims = decode(tokens.create_access_token(user_id, "tutor@lumen.io", Role.TUTOR))

            assert {key: claims[key] for key in ("sub", "email", "role", "type")} == {
                "sub": str(user_id),
                "email": "tutor@lumen.io",
                "role": "TUTOR",
                "type": "access",
            }

        # GIVEN an access token of a student
        # WHEN it is decoded
        # THEN the id and the role are the same
        def test_round_trips_the_user_and_role(self, tokens, user_id):
            token = tokens.create_access_token(user_id, "tutor@lumen.io", Role.STUDENT)

            validated = tokens.decode_access_token(token)

            assert (validated.user_id, validated.role) == (user_id, Role.STUDENT)

    class TestRefreshToken:
        # GIVEN a user whose tokens carry version 3
        # WHEN a refresh token is created
        # THEN it carries the id, its type and the version
        def test_carries_the_user_and_the_token_version(self, tokens, user_id):
            claims = decode(tokens.create_refresh_token(user_id, 3))

            assert {key: claims[key] for key in ("sub", "type", "ver")} == {
                "sub": str(user_id),
                "type": "refresh",
                "ver": 3,
            }

        # GIVEN a refresh token with version 3
        # WHEN it is decoded
        # THEN the id and the version are the same
        def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
            validated = tokens.decode_refresh_token(tokens.create_refresh_token(user_id, 3))

            assert (validated.user_id, validated.token_version) == (user_id, 3)

        # GIVEN an old refresh token without a version
        # WHEN it is decoded
        # THEN it counts as version zero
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
        # GIVEN a user whose tokens carry version 2
        # WHEN a password reset token is created
        # THEN it carries the id, its type and the version
        def test_carries_the_user_and_the_token_version(self, tokens, user_id):
            claims = decode(tokens.create_password_reset_token(user_id, 2))

            assert {key: claims[key] for key in ("sub", "type", "ver")} == {
                "sub": str(user_id),
                "type": "password_reset",
                "ver": 2,
            }

        # GIVEN a password reset token with version 2
        # WHEN it is decoded
        # THEN the id and the version are the same
        def test_round_trips_the_user_and_the_token_version(self, tokens, user_id):
            validated = tokens.decode_password_reset_token(
                tokens.create_password_reset_token(user_id, 2)
            )

            assert (validated.user_id, validated.token_version) == (user_id, 2)

        # GIVEN a password reset token that has expired
        # WHEN it is decoded
        # THEN it is refused as expired
        def test_rejects_an_expired_link(self, tokens, user_id):
            expired = PyJWTService(
                SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=-1)
            )

            with pytest.raises(TokenExpiredError):
                tokens.decode_password_reset_token(expired.create_password_reset_token(user_id, 0))

        # GIVEN a password reset token without a version
        # WHEN it is decoded
        # THEN it is refused as invalid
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

    # GIVEN a different lifetime for each type of token
    # WHEN a token of one type is created
    # THEN it expires after its own lifetime
    @pytest.mark.parametrize(
        ("issued", "window"),
        [
            ("access", timedelta(minutes=15)),
            ("refresh", timedelta(days=7)),
            ("reset", timedelta(minutes=30)),
        ],
        ids=["access", "refresh", "reset"],
    )
    def test_expires_after_its_configured_window(self, user_id, issued, window):
        tokens = PyJWTService(
            SECRET, timedelta(minutes=15), timedelta(days=7), timedelta(minutes=30)
        )

        claims = decode(ISSUERS[issued](tokens, user_id))

        assert claims["exp"] - claims["iat"] == window.total_seconds()

    # GIVEN a token of one type
    # WHEN it is decoded as a token of another type
    # THEN it is refused
    @pytest.mark.parametrize(
        ("issued", "decoded"),
        [(issued, decoded) for issued in ISSUERS for decoded in DECODERS if issued != decoded],
        ids=lambda kind: kind,
    )
    def test_refuses_a_token_of_another_type(self, tokens, user_id, issued, decoded):
        with pytest.raises(AuthenticationError, match="Invalid token type"):
            DECODERS[decoded](tokens, ISSUERS[issued](tokens, user_id))

    class TestValidation:
        # GIVEN an access token signed with another secret
        # WHEN it is decoded
        # THEN it is refused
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

        # GIVEN an access token without a signature
        # WHEN it is decoded
        # THEN it is refused
        def test_rejects_an_unsigned_token(self, tokens, user_id):
            unsigned = jwt.encode({"sub": str(user_id), "type": "access"}, key="", algorithm="none")

            with pytest.raises(AuthenticationError):
                tokens.decode_access_token(unsigned)

        # GIVEN a text that is not a token and an access token that has expired
        # WHEN both are decoded
        # THEN the errors differ, and only the second one says that the token has expired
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

        # GIVEN an empty text or three parts of garbage
        # WHEN it is decoded as an access token
        # THEN it is refused
        @pytest.mark.parametrize("token", ["", "a.b.c"], ids=["empty", "three-garbage-parts"])
        def test_rejects_a_malformed_token(self, tokens, token):
            with pytest.raises(AuthenticationError):
                tokens.decode_access_token(token)

        # GIVEN an access token with a role that does not exist
        # WHEN it is decoded
        # THEN it is refused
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

        # GIVEN an access token whose user id is not a UUID
        # WHEN it is decoded
        # THEN it is refused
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


class TestFernetTokenEncryptor:
    @pytest.fixture
    def encryptor(self) -> FernetTokenEncryptor:
        return FernetTokenEncryptor(KEY)

    # GIVEN a token, an empty one or one with letters outside ASCII
    # WHEN it is encrypted and decrypted
    # THEN the result is the same token
    @pytest.mark.parametrize(
        "token", ["ya29.a0-google-token", "", "żółć-токен"], ids=["token", "empty", "non-ascii"]
    )
    def test_decrypts_what_it_encrypted(self, encryptor, token):
        assert encryptor.decrypt(encryptor.encrypt(token)) == token

    # GIVEN a token
    # WHEN it is encrypted twice
    # THEN the token is not visible, and the two results differ
    def test_hides_the_token_behind_a_fresh_ciphertext_every_time(self, encryptor):
        first = encryptor.encrypt("ya29.a0-google-token")

        assert "ya29.a0-google-token" not in first
        assert first != encryptor.encrypt("ya29.a0-google-token")

    # GIVEN no token
    # WHEN it is encrypted and decrypted
    # THEN the result is empty both times
    def test_passes_none_through_both_ways(self, encryptor):
        assert (encryptor.encrypt(None), encryptor.decrypt(None)) == (None, None)

    # GIVEN a text encrypted with another key, garbage or a changed text
    # WHEN it is decrypted
    # THEN an error says that the token could not be decrypted
    @pytest.mark.parametrize("source", ["other-key", "garbage", "tampered"])
    def test_rejects_a_ciphertext_it_did_not_produce(self, encryptor, source):
        if source == "other-key":
            ciphertext = FernetTokenEncryptor(Fernet.generate_key().decode()).encrypt("token")
        elif source == "garbage":
            ciphertext = "not-a-token"
        else:
            original = encryptor.encrypt("token")
            ciphertext = original[:-2] + ("AA" if original[-2:] != "AA" else "BB")

        with pytest.raises(InvalidStateError, match="could not be decrypted"):
            encryptor.decrypt(ciphertext)
