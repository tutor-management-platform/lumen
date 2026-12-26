from abc import abstractmethod
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.domain.user import TutorProfile, User
from lumen.shared.domain.ids import UserId


class UserRepository(Protocol):
    @abstractmethod
    async def create(self, user: User) -> None: ...

    @abstractmethod
    async def update(self, user: User) -> None: ...

    @abstractmethod
    async def record_login(self, user: User) -> None: ...

    @abstractmethod
    async def get_by_id(self, user_id: UserId) -> User | None: ...

    @abstractmethod
    async def get_for_update(self, user_id: UserId) -> User | None: ...

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None: ...

    @abstractmethod
    async def exists_by_email(self, email: str) -> bool: ...

    @abstractmethod
    async def get_by_ids(self, user_ids: Sequence[UserId]) -> list[User]: ...

    @abstractmethod
    async def delete(self, user_id: UserId) -> None: ...

    @abstractmethod
    async def delete_deactivated_before(self, cutoff: datetime) -> list[str | None]: ...


class TutorProfileRepository(Protocol):
    @abstractmethod
    async def create(self, profile: TutorProfile) -> None: ...

    @abstractmethod
    async def update(self, profile: TutorProfile) -> None: ...

    @abstractmethod
    async def get_by_user_id(self, user_id: UserId) -> TutorProfile | None: ...


class OAuthConnectionRepository(Protocol):
    @abstractmethod
    async def create(self, connection: OAuthConnection) -> None: ...

    @abstractmethod
    async def update(self, connection: OAuthConnection) -> None: ...

    @abstractmethod
    async def get_by_provider_user_id(
        self, provider: OAuthProvider, provider_user_id: str, *, for_update: bool = False
    ) -> OAuthConnection | None: ...

    @abstractmethod
    async def get_by_user_id(
        self, user_id: UserId, provider: OAuthProvider, *, for_update: bool = False
    ) -> OAuthConnection | None: ...
