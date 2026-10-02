from abc import abstractmethod
from typing import Protocol

from lumen.identity.application.provider_token.common import ProviderAccessToken


class ProviderTokenRefresher(Protocol):
    @abstractmethod
    async def refresh(self, refresh_token: str) -> ProviderAccessToken: ...
