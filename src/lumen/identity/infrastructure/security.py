import asyncio
from datetime import timedelta
from functools import cache
from secrets import token_urlsafe
from typing import Any, Literal

import jwt
from argon2 import PasswordHasher as Argon2Hasher
from argon2.exceptions import Argon2Error
from cryptography.fernet import Fernet, InvalidToken
from pydantic import ValidationError

from lumen.identity.application.ports import (
    AccessClaims,
    PasswordHasher,
    PasswordResetClaims,
    RefreshClaims,
    TokenEncryptor,
    TokenService,
)
from lumen.identity.domain.exceptions import TokenExpiredError
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import AuthenticationError, InvalidStateError

MEMORY_COST = 19456
TIME_COST = 2
PARALLELISM = 1
ALGORITHM = "HS256"
ACCESS: Literal["access"] = "access"
REFRESH: Literal["refresh"] = "refresh"
RESET: Literal["password_reset"] = "password_reset"


def _build() -> Argon2Hasher:
    return Argon2Hasher(memory_cost=MEMORY_COST, time_cost=TIME_COST, parallelism=PARALLELISM)


@cache
def _dummy_hash() -> str:
    return _build().hash(token_urlsafe())


class Argon2PasswordHasher(PasswordHasher):
    def __init__(self) -> None:
        self.hasher = _build()

    async def hash(self, raw_password: str) -> str:
        return await asyncio.to_thread(self.hasher.hash, raw_password)

    async def verify(self, raw_password: str, password_hash: str) -> bool:
        return await asyncio.to_thread(self._verify, raw_password, password_hash)

    async def spend_verify_time(self, raw_password: str) -> None:
        await self.verify(raw_password, _dummy_hash())

    def _verify(self, raw_password: str, password_hash: str) -> bool:
        try:
            return self.hasher.verify(password_hash, raw_password)
        except (Argon2Error, ValueError):
            return False


class PyJWTService(TokenService):
    def __init__(
        self,
        secret: str,
        access_expiration: timedelta,
        refresh_expiration: timedelta,
        password_reset_expiration: timedelta,
    ) -> None:
        self.secret = secret
        self.access_expiration = access_expiration
        self.refresh_expiration = refresh_expiration
        self.password_reset_expiration = password_reset_expiration

    def create_access_token(self, user_id: UserId, email: str, role: Role) -> str:
        return self._encode(
            {"sub": str(user_id), "email": email, "role": role.value, "type": ACCESS},
            self.access_expiration,
        )

    def create_refresh_token(self, user_id: UserId, token_version: int) -> str:
        return self._encode(
            {"sub": str(user_id), "type": REFRESH, "ver": token_version}, self.refresh_expiration
        )

    def create_password_reset_token(self, user_id: UserId, token_version: int) -> str:
        return self._encode(
            {"sub": str(user_id), "type": RESET, "ver": token_version},
            self.password_reset_expiration,
        )

    def decode_access_token(self, token: str) -> AccessClaims:
        claims = self._decode(token, ACCESS)
        try:
            return AccessClaims(user_id=claims.get("sub"), role=claims.get("role"))
        except ValidationError as error:
            raise AuthenticationError("Invalid token") from error

    def decode_refresh_token(self, token: str) -> RefreshClaims:
        claims = self._decode(token, REFRESH)
        try:
            return RefreshClaims(user_id=claims.get("sub"), token_version=claims.get("ver", 0))
        except ValidationError as error:
            raise AuthenticationError("Invalid token") from error

    def decode_password_reset_token(self, token: str) -> PasswordResetClaims:
        claims = self._decode(token, RESET)
        try:
            return PasswordResetClaims(user_id=claims.get("sub"), token_version=claims.get("ver"))
        except ValidationError as error:
            raise AuthenticationError("Invalid token") from error

    def _encode(self, claims: dict[str, Any], expiration: timedelta) -> str:
        now = utcnow()
        return jwt.encode(
            claims | {"iat": now, "exp": now + expiration}, self.secret, algorithm=ALGORITHM
        )

    def _decode(
        self, token: str, expected_type: Literal["access", "refresh", "password_reset"]
    ) -> dict[str, Any]:
        try:
            claims: dict[str, Any] = jwt.decode(token, self.secret, algorithms=[ALGORITHM])
        except jwt.ExpiredSignatureError as error:
            raise TokenExpiredError("Token has expired") from error
        except jwt.PyJWTError as error:
            raise AuthenticationError("Invalid token") from error

        if claims.get("type") != expected_type:
            raise AuthenticationError("Invalid token type")
        return claims


class FernetTokenEncryptor(TokenEncryptor):
    def __init__(self, key: str) -> None:
        self.fernet = Fernet(key)

    def encrypt(self, plaintext: str | None) -> str | None:
        if plaintext is None:
            return None
        return self.fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str | None) -> str | None:
        if ciphertext is None:
            return None
        try:
            return self.fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as error:
            raise InvalidStateError("Stored provider token could not be decrypted") from error
