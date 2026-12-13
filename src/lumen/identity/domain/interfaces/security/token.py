from abc import abstractmethod
from typing import Protocol

from pydantic import BaseModel

from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import UserId


class AccessClaims(BaseModel):
    user_id: UserId
    role: Role


class RefreshClaims(BaseModel):
    user_id: UserId
    token_version: int


class PasswordResetClaims(BaseModel):
    user_id: UserId
    token_version: int


class TokenService(Protocol):
    @abstractmethod
    def create_access_token(self, user_id: UserId, email: str, role: Role) -> str: ...

    @abstractmethod
    def create_refresh_token(self, user_id: UserId, token_version: int) -> str: ...

    @abstractmethod
    def create_password_reset_token(self, user_id: UserId, token_version: int) -> str: ...

    @abstractmethod
    def decode_access_token(self, token: str) -> AccessClaims: ...

    @abstractmethod
    def decode_refresh_token(self, token: str) -> RefreshClaims: ...

    @abstractmethod
    def decode_password_reset_token(self, token: str) -> PasswordResetClaims: ...
