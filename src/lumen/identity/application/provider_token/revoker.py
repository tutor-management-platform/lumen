from abc import abstractmethod
from typing import Protocol


class ProviderTokenRevoker(Protocol):
    @abstractmethod
    async def revoke_token(self, token: str) -> None: ...
