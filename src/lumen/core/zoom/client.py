from typing import Any

import httpx

from lumen.core.json_api import JsonApiClient


class ZoomClient(JsonApiClient):
    service = "Zoom"

    def __init__(self, http_client: httpx.AsyncClient, client_id: str, client_secret: str) -> None:
        super().__init__(http_client)
        self.client_id = client_id
        self.client_secret = client_secret

    async def get_me(self, access_token: str) -> dict[str, Any]:
        return await self._request("GET", "https://api.zoom.us/v2/users/me", bearer=access_token)

    async def create_meeting(self, access_token: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "https://api.zoom.us/v2/users/me/meetings",
            bearer=access_token,
            json={"type": 3},
        )

    async def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        basic, data = self._authenticate(
            {"grant_type": "refresh_token", "refresh_token": refresh_token}
        )
        return await self._request("POST", "https://zoom.us/oauth/token", basic=basic, data=data)

    async def revoke_token(self, token: str) -> None:
        basic, data = self._authenticate({"token": token})
        await self._send("POST", "https://zoom.us/oauth/revoke", basic=basic, data=data)

    def _authenticate(self, data: dict[str, str]) -> tuple[tuple[str, str] | None, dict[str, str]]:
        if self.client_secret:
            return (self.client_id, self.client_secret), data
        return None, data | {"client_id": self.client_id}
