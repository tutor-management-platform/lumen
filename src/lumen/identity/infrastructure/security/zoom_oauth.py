from authlib.integrations.starlette_client import OAuth
from starlette.requests import Request
from starlette.responses import RedirectResponse

from lumen.core.config import Settings
from lumen.core.errors import AuthenticationError
from lumen.core.zoom import ZoomClient
from lumen.identity.application.dto.oauth import OAuthUserInfo
from lumen.identity.domain.enums import OAuthProvider
from lumen.identity.infrastructure.security.oauth_consent import OAuthConsentClient, token_expiry

PROVIDER_NAME = "zoom"


def register_zoom(oauth: OAuth, settings: Settings) -> None:
    secret = settings.zoom_client_secret.get_secret_value()
    oauth.register(
        name=PROVIDER_NAME,
        client_id=settings.zoom_client_id,
        client_secret=secret or None,
        authorize_url="https://zoom.us/oauth/authorize",
        access_token_url="https://zoom.us/oauth/token",  # noqa: S106
        client_kwargs={
            "code_challenge_method": "S256",
            "token_endpoint_auth_method": "client_secret_basic" if secret else "none",
        },
    )


class ZoomOAuthClient(OAuthConsentClient):
    def __init__(self, oauth: OAuth, zoom: ZoomClient) -> None:
        self.client = oauth.create_client(PROVIDER_NAME)
        self.zoom = zoom

    async def start_consent(
        self, request: Request, redirect_uri: str, scope: str
    ) -> RedirectResponse:
        response: RedirectResponse = await self.client.authorize_redirect(
            request, redirect_uri, scope=scope
        )
        return response

    async def complete(self, request: Request) -> OAuthUserInfo:
        token = await self.client.authorize_access_token(request)
        me = await self.zoom.get_me(token["access_token"])
        user_id = me.get("id")
        email = me.get("email")
        if not user_id or not email:
            raise AuthenticationError("Zoom did not return the required profile attributes")

        return OAuthUserInfo(
            provider=OAuthProvider.ZOOM,
            provider_user_id=user_id,
            email=email,
            access_token=token["access_token"],
            refresh_token=token.get("refresh_token"),
            token_expires_at=token_expiry(token),
            scope=token.get("scope"),
        )
