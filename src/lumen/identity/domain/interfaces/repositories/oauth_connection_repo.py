from abc import abstractmethod
from typing import Protocol

from lumen.identity.domain.entities import OAuthConnection
from lumen.identity.domain.enums import OAuthProvider
from lumen.shared.domain.ids import UserId


class OAuthConnectionRepository(Protocol):
    @abstractmethod
    async def create(self, connection: OAuthConnection) -> None: ...

    @abstractmethod
    async def update(self, connection: OAuthConnection) -> None: ...

    @abstractmethod
    async def get_by_provider_user_id(
        self, provider: OAuthProvider, provider_user_id: str
    ) -> OAuthConnection | None: ...

    @abstractmethod
    async def get_by_user_id(
        self, user_id: UserId, provider: OAuthProvider, *, for_update: bool = False
    ) -> OAuthConnection | None: ...
