from abc import abstractmethod
from typing import Protocol


class ProviderTokenRevoker(Protocol):
    @abstractmethod
    async def revoke(self, token: str) -> None: ...
