from abc import abstractmethod
from typing import Protocol

from starlette.requests import Request
from starlette.responses import RedirectResponse

from lumen.identity.application.dto.oauth import OAuthUserInfo


class OAuthConsentClient(Protocol):
    @abstractmethod
    async def start_consent(
        self, request: Request, redirect_uri: str, scope: str
    ) -> RedirectResponse: ...

    @abstractmethod
    async def complete(self, request: Request) -> OAuthUserInfo: ...
