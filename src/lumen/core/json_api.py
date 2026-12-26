from typing import Any, ClassVar

import httpx

from lumen.shared.errors import ExternalServiceError, InvalidGrantError

INVALID_GRANT = "invalid_grant"


class JsonApiClient:
    service: ClassVar[str]

    def __init__(self, http_client: httpx.AsyncClient) -> None:
        self.http_client = http_client

    async def _request(
        self,
        method: str,
        url: str,
        *,
        bearer: str | None = None,
        basic: tuple[str, str] | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        response = await self._send(method, url, bearer=bearer, basic=basic, json=json, data=data)
        try:
            body = response.json()
        except ValueError as error:
            raise ExternalServiceError(
                f"{self.service} returned an unexpected body on {method} {url}"
            ) from error

        if not isinstance(body, dict):
            raise ExternalServiceError(
                f"{self.service} returned an unexpected body on {method} {url}"
            )
        return body

    async def _send(
        self,
        method: str,
        url: str,
        *,
        bearer: str | None = None,
        basic: tuple[str, str] | None = None,
        json: dict[str, Any] | None = None,
        data: dict[str, str] | None = None,
    ) -> httpx.Response:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else None
        try:
            response = await self.http_client.request(
                method, url, headers=headers, auth=basic, json=json, data=data
            )
            response.raise_for_status()
        except httpx.HTTPStatusError as error:
            error_type = (
                InvalidGrantError
                if _error_code(error.response) == INVALID_GRANT
                else ExternalServiceError
            )
            raise error_type(
                f"{self.service} answered {error.response.status_code} on {method} {url}: "
                f"{_reason(error.response)}",
                error.response.status_code,
            ) from error
        except httpx.HTTPError as error:
            raise ExternalServiceError(
                f"{self.service} is unreachable on {method} {url}: {type(error).__name__}"
            ) from error
        return response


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
        return str(body.get("error_description") or body.get("reason") or error)
    return str(body.get("message", response.reason_phrase))
