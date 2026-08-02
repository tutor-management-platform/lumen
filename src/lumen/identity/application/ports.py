from dataclasses import dataclass
from typing import Protocol

from lumen.identity.domain.role import Role
from lumen.shared.domain.ids import UserId


@dataclass(frozen=True, slots=True)
class AccessClaims:
    user_id: UserId
    role: Role


@dataclass(frozen=True, slots=True)
class RefreshClaims:
    user_id: UserId
    token_version: int


class PasswordHasher(Protocol):
    def hash(self, raw_password: str) -> str: ...

    def matches(self, raw_password: str, password_hash: str) -> bool: ...


class TokenProvider(Protocol):
    def generate_access_token(self, user_id: UserId, email: str, role: Role) -> str: ...

    def generate_refresh_token(self, user_id: UserId, token_version: int) -> str: ...

    def validate_access_token(self, token: str) -> AccessClaims: ...

    def validate_refresh_token(self, token: str) -> RefreshClaims: ...
