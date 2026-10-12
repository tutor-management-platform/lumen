from datetime import UTC, datetime
from typing import Any

from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request
from starlette.responses import RedirectResponse

from lumen.core.config import GOOGLE_METADATA_URL, Settings
from lumen.core.errors import AuthenticationError
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.security.oauth_consent import OAuthConsentClient

# TODO: move to dedicated enum
PROVIDER_NAME = "google"


def build_oauth_registry(settings: Settings) -> OAuth:
    oauth = OAuth()
    oauth.register(
        name=PROVIDER_NAME,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret.get_secret_value(),
        server_metadata_url=GOOGLE_METADATA_URL,
        client_kwargs={"scope": settings.google_scope, "code_challenge_method": "S256"},
    )
    return oauth


def to_user_info(claims: dict[str, Any], token: dict[str, Any]) -> OAuthUserInfo:
    if not claims.get("email_verified"):
        raise AuthenticationError("Google has not verified this email address")

    subject = claims.get("sub")
    email = claims.get("email")
    if not subject or not email:
        raise AuthenticationError("Google did not return the required profile attributes")

    return OAuthUserInfo(
        provider=OAuthProvider.GOOGLE,
        provider_user_id=subject,
        email=email,
        full_name=claims.get("name"),
        photo_url=claims.get("picture"),
        access_token=token.get("access_token"),
        refresh_token=token.get("refresh_token"),
        token_expires_at=_expiry(token.get("expires_at")),
        scope=token.get("scope"),
    )


def _expiry(expires_at: int | None) -> datetime | None:
    return datetime.fromtimestamp(expires_at, UTC) if expires_at else None


class GoogleOAuthClient(OAuthConsentClient):
    def __init__(self, oauth: OAuth) -> None:
        self.client = oauth.create_client(PROVIDER_NAME)

    async def start(self, request: Request, redirect_uri: str) -> RedirectResponse:
        response: RedirectResponse = await self.client.authorize_redirect(
            request, redirect_uri, access_type="offline", include_granted_scopes="true"
        )
        return response

    async def start_consent(
        self, request: Request, redirect_uri: str, scope: str
    ) -> RedirectResponse:
        response: RedirectResponse = await self.client.authorize_redirect(
            request,
            redirect_uri,
            scope=scope,
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )
        return response

    async def complete(self, request: Request) -> OAuthUserInfo:
        token = await self.client.authorize_access_token(request)
        claims = token.get("userinfo")
        if not claims:
            raise AuthenticationError("Google did not return an id token")
        return to_user_info(claims, token)
