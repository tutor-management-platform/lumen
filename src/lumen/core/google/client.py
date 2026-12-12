from typing import Any

import httpx

from lumen.core.json_api import JsonApiClient


class GoogleClient(JsonApiClient):
    service = "Google"

    def __init__(self, http_client: httpx.AsyncClient, client_id: str, client_secret: str) -> None:
        super().__init__(http_client)
        self.client_id = client_id
        self.client_secret = client_secret

    async def create_meet_space(self, access_token: str) -> dict[str, Any]:
        return await self._request(
            "POST", "https://meet.googleapis.com/v2/spaces", bearer=access_token, json={}
        )

    async def refresh_access_token(self, refresh_token: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "https://oauth2.googleapis.com/token",
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self.client_id,
                "client_secret": self.client_secret,
            },
        )

    async def revoke_token(self, token: str) -> None:
        await self._send("POST", "https://oauth2.googleapis.com/revoke", data={"token": token})
