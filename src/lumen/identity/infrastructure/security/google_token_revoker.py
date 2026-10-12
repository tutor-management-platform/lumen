from lumen.core.google import GoogleClient
from lumen.identity.application.provider_token import ProviderTokenRevoker


class GoogleTokenRevoker(ProviderTokenRevoker):
    def __init__(self, google: GoogleClient) -> None:
        self.google = google

    async def revoke(self, token: str) -> None:
        await self.google.revoke_token(token)
