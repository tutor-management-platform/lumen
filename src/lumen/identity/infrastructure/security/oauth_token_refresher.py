from datetime import timedelta

from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.core.zoom import ZoomClient
from lumen.identity.application.provider_token import ProviderAccessToken, ProviderTokenRefresher
from lumen.shared.domain.mixins import utcnow


class OAuthTokenRefresher(ProviderTokenRefresher):
    def __init__(self, client: GoogleClient | ZoomClient) -> None:
        self.client = client

    async def refresh(self, refresh_token: str) -> ProviderAccessToken:
        token = await self.client.refresh_access_token(refresh_token)
        try:
            return ProviderAccessToken(
                access_token=token["access_token"],
                refresh_token=token.get("refresh_token"),
                expires_at=utcnow() + timedelta(seconds=token["expires_in"]),
                scope=token.get("scope"),
            )
        except (KeyError, TypeError, ValueError) as error:
            raise ExternalServiceError(
                f"{self.client.service} token endpoint returned an unexpected body"
            ) from error
