from abc import abstractmethod
from typing import Protocol

from pydantic import AwareDatetime, BaseModel

from lumen.identity.domain.user import Role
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


class PasswordHasher(Protocol):
    @abstractmethod
    async def hash(self, raw_password: str) -> str: ...

    @abstractmethod
    async def verify(self, raw_password: str, password_hash: str) -> bool: ...

    @abstractmethod
    async def spend_verify_time(self, raw_password: str) -> None: ...


class TokenEncryptor(Protocol):
    @abstractmethod
    def encrypt(self, plaintext: str | None) -> str | None: ...

    @abstractmethod
    def decrypt(self, ciphertext: str | None) -> str | None: ...


class ProviderAccessToken(BaseModel):
    access_token: str
    refresh_token: str | None = None
    expires_at: AwareDatetime
    scope: str | None = None


class ProviderTokenRefresher(Protocol):
    @abstractmethod
    async def refresh(self, refresh_token: str) -> ProviderAccessToken: ...


class ProviderTokenRevoker(Protocol):
    @abstractmethod
    async def revoke_token(self, token: str) -> None: ...
