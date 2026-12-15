from typing import Any
from urllib.parse import quote

import httpx

from lumen.core.json_api import JsonApiClient

CALENDAR_API = "https://www.googleapis.com/calendar/v3/calendars"


class GoogleClient(JsonApiClient):
    service = "Google"

    def __init__(self, http_client: httpx.AsyncClient, client_id: str, client_secret: str) -> None:
        super().__init__(http_client)
        self.client_id = client_id
        self.client_secret = client_secret

    async def download_photo(self, url: str) -> tuple[bytes, str]:
        response = await self._send("GET", url)
        return response.content, response.headers.get("content-type", "")

    async def create_meet_space(self, access_token: str) -> dict[str, Any]:
        return await self._request(
            "POST", "https://meet.googleapis.com/v2/spaces", bearer=access_token, json={}
        )

    async def insert_calendar(
        self, access_token: str, summary: str, time_zone: str
    ) -> dict[str, Any]:
        return await self._request(
            "POST",
            CALENDAR_API,
            bearer=access_token,
            json={"summary": summary, "timeZone": time_zone},
        )

    async def get_calendar(self, access_token: str, calendar_id: str) -> dict[str, Any]:
        return await self._request("GET", _calendar_url(calendar_id), bearer=access_token)

    async def insert_event(
        self, access_token: str, calendar_id: str, event: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request(
            "POST", _events_url(calendar_id), bearer=access_token, json=event
        )

    async def patch_event(
        self, access_token: str, calendar_id: str, event_id: str, event: dict[str, Any]
    ) -> dict[str, Any]:
        return await self._request(
            "PATCH", _events_url(calendar_id, event_id), bearer=access_token, json=event
        )

    async def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None:
        await self._send("DELETE", _events_url(calendar_id, event_id), bearer=access_token)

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


def _calendar_url(calendar_id: str) -> str:
    return f"{CALENDAR_API}/{quote(calendar_id, safe='')}"


def _events_url(calendar_id: str, event_id: str | None = None) -> str:
    url = f"{_calendar_url(calendar_id)}/events"
    return f"{url}/{event_id}" if event_id else url
