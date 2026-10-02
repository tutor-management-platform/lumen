from typing import Any

import httpx

from lumen.core.errors import ExternalServiceError


class GoogleClient:
    def __init__(self, http_client: httpx.AsyncClient, client_id: str, client_secret: str) -> None:
        self.http_client = http_client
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

    async def _request(
        self,
        method: str,
        url: str,
        *,
        bearer: str | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else None
        try:
            response = await self.http_client.request(
                method, url, headers=headers, json=json, data=data
            )
            response.raise_for_status()
            body = response.json()
        except httpx.HTTPStatusError as error:
            raise ExternalServiceError(
                f"Google answered {error.response.status_code} on {method} {url}: "
                f"{_reason(error.response)}"
            ) from error
        except httpx.HTTPError as error:
            raise ExternalServiceError(
                f"Google is unreachable on {method} {url}: {type(error).__name__}"
            ) from error
        except ValueError as error:
            raise ExternalServiceError(
                f"Google returned an unexpected body on {method} {url}"
            ) from error

        if not isinstance(body, dict):
            raise ExternalServiceError(f"Google returned an unexpected body on {method} {url}")
        return body


def _reason(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.reason_phrase

    error = body.get("error") if isinstance(body, dict) else None
    if isinstance(error, dict):
        return str(error.get("message", response.reason_phrase))
    if isinstance(error, str):
        return str(body.get("error_description", error))
    return response.reason_phrase
