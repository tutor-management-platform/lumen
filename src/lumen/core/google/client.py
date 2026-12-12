from typing import Any
from urllib.parse import quote

import httpx

from lumen.core.errors import ExternalServiceError, InvalidGrantError

INVALID_GRANT = "invalid_grant"
CALENDAR_API = "https://www.googleapis.com/calendar/v3/calendars"


class GoogleClient:
    def __init__(self, http_client: httpx.AsyncClient, client_id: str, client_secret: str) -> None:
        self.http_client = http_client
        self.client_id = client_id
        self.client_secret = client_secret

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

    async def _request(
        self,
        method: str,
        url: str,
        *,
        bearer: str | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        response = await self._send(method, url, bearer=bearer, json=json, data=data)
        try:
            body = response.json()
        except ValueError as error:
            raise ExternalServiceError(
                f"Google returned an unexpected body on {method} {url}"
            ) from error

        if not isinstance(body, dict):
            raise ExternalServiceError(f"Google returned an unexpected body on {method} {url}")
        return body

    async def _send(
        self,
        method: str,
        url: str,
        *,
        bearer: str | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else None
        try:
            response = await self.http_client.request(
                method, url, headers=headers, json=json, data=data
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            error_type = (
                InvalidGrantError
                if _error_code(error.response) == INVALID_GRANT
                else ExternalServiceError
            )
            raise error_type(
                f"Google answered {error.response.status_code} on {method} {url}: "
                f"{_reason(error.response)}",
                error.response.status_code,
            ) from error
        except httpx.HTTPError as error:
            raise ExternalServiceError(
                f"Google is unreachable on {method} {url}: {type(error).__name__}"
            ) from error
        return response


def _calendar_url(calendar_id: str) -> str:
    return f"{CALENDAR_API}/{quote(calendar_id, safe='')}"


def _events_url(calendar_id: str, event_id: str | None = None) -> str:
    url = f"{_calendar_url(calendar_id)}/events"
    return f"{url}/{event_id}" if event_id else url


def _body(response: httpx.Response) -> object:
    try:
        return response.json()
    except ValueError:
        return None


def _error_code(response: httpx.Response) -> str | None:
    body = _body(response)
    error = body.get("error") if isinstance(body, dict) else None
    return error if isinstance(error, str) else None


def _reason(response: httpx.Response) -> str:
    body = _body(response)
    if not isinstance(body, dict):
        return response.reason_phrase

    error = body.get("error")
    if isinstance(error, dict):
        return str(error.get("message", response.reason_phrase))
    if isinstance(error, str):
        return str(body.get("error_description", error))
    return response.reason_phrase
