from abc import abstractmethod
from datetime import UTC, datetime
from typing import Any, Protocol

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


def token_expiry(token: dict[str, Any]) -> datetime | None:
    expires_at = token.get("expires_at")
    return datetime.fromtimestamp(expires_at, UTC) if expires_at else None
