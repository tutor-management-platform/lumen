from datetime import timedelta
from typing import Any, Literal

import jwt
from pydantic import ValidationError

from lumen.core.errors import AuthenticationError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.exceptions import TokenExpiredError
from lumen.identity.domain.interfaces.security import (
    AccessClaims,
    PasswordResetClaims,
    RefreshClaims,
    TokenService,
)
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow

ALGORITHM = "HS256"
ACCESS: Literal["access"] = "access"
REFRESH: Literal["refresh"] = "refresh"
RESET: Literal["password_reset"] = "password_reset"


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
