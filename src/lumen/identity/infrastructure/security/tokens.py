from datetime import UTC, datetime, timedelta
from typing import Any, Final, Literal
from uuid import UUID

import jwt

from lumen.core.errors import AuthenticationError
from lumen.identity.application.ports import AccessClaims, RefreshClaims
from lumen.identity.domain.role import Role
from lumen.shared.domain.ids import UserId

ALGORITHM = "HS256"
ACCESS: Final = "access"
REFRESH: Final = "refresh"


class JwtTokenProvider:
    def __init__(
        self, secret: str, access_expiration: timedelta, refresh_expiration: timedelta
    ) -> None:
        self._secret = secret
        self._access_expiration = access_expiration
        self._refresh_expiration = refresh_expiration

    def generate_access_token(self, user_id: UserId, email: str, role: Role) -> str:
        return self._encode(
            {"sub": str(user_id), "email": email, "role": role.value, "type": ACCESS},
            self._access_expiration,
        )

    def generate_refresh_token(self, user_id: UserId, token_version: int) -> str:
        return self._encode(
            {"sub": str(user_id), "type": REFRESH, "ver": token_version},
            self._refresh_expiration,
        )

    def validate_access_token(self, token: str) -> AccessClaims:
        claims = self._decode(token, ACCESS)
        try:
            role = Role(claims["role"])
        except (KeyError, ValueError) as error:
            raise AuthenticationError("Invalid token") from error
        return AccessClaims(user_id=self._subject(claims), role=role)

    def validate_refresh_token(self, token: str) -> RefreshClaims:
        claims = self._decode(token, REFRESH)
        version = claims.get("ver", 0)
        if not isinstance(version, int):
            raise AuthenticationError("Invalid token")
        return RefreshClaims(user_id=self._subject(claims), token_version=version)

    def _encode(self, claims: dict[str, Any], expiration: timedelta) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            claims | {"iat": now, "exp": now + expiration}, self._secret, algorithm=ALGORITHM
        )

    def _decode(self, token: str, expected_type: Literal["access", "refresh"]) -> dict[str, Any]:
        try:
            claims: dict[str, Any] = jwt.decode(token, self._secret, algorithms=[ALGORITHM])
        except jwt.PyJWTError as error:
            raise AuthenticationError("Invalid token") from error

        if claims.get("type") != expected_type:
            raise AuthenticationError("Invalid token type")
        return claims

    @staticmethod
    def _subject(claims: dict[str, Any]) -> UserId:
        try:
            return UserId(UUID(claims["sub"]))
        except (KeyError, TypeError, ValueError) as error:
            raise AuthenticationError("Invalid token") from error
