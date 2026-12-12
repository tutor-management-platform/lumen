import base64
from typing import Any

import httpx
import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.core.json_api import JsonApiClient


class AcmeClient(JsonApiClient):
    service = "Acme"

    async def get(self, **auth: Any) -> dict[str, Any]:
        return await self._request("GET", "https://acme.test/thing", **auth)


def acme(answer: httpx.Response, requests: list[httpx.Request] | None = None) -> AcmeClient:
    def handle(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        return answer

    return AcmeClient(httpx.AsyncClient(transport=httpx.MockTransport(handle)))


class TestAuthorization:
    async def test_sends_a_bearer_token(self):
        requests: list[httpx.Request] = []

        await acme(httpx.Response(200, json={}), requests).get(bearer="token")

        assert requests[0].headers["Authorization"] == "Bearer token"

    async def test_sends_basic_app_credentials(self):
        requests: list[httpx.Request] = []

        await acme(httpx.Response(200, json={}), requests).get(basic=("id", "secret"))

        assert (
            requests[0].headers["Authorization"]
            == "Basic " + base64.b64encode(b"id:secret").decode()
        )


class TestErrors:
    @pytest.mark.parametrize(
        ("body", "reason"),
        [
            ({"error": {"message": "quota exceeded"}}, "quota exceeded"),
            ({"error": "access_denied", "error_description": "no access"}, "no access"),
            ({"error": "access_denied", "reason": "Invalid client"}, "Invalid client"),
            ({"code": 124, "message": "Invalid access token."}, "Invalid access token."),
            ({"code": 124}, "Bad Request"),
        ],
        ids=["google-api", "oauth-description", "oauth-reason", "zoom-api", "no-message"],
    )
    async def test_names_the_service_and_its_reason(self, body, reason):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(httpx.Response(400, json=body)).get()

        assert str(raised.value) == f"Acme answered 400 on GET https://acme.test/thing: {reason}"

    async def test_tells_a_revoked_grant_apart(self):
        with pytest.raises(InvalidGrantError):
            await acme(httpx.Response(400, json={"error": "invalid_grant"})).get()

    async def test_reports_a_body_that_is_not_an_object(self):
        with pytest.raises(ExternalServiceError, match="Acme returned an unexpected body"):
            await acme(httpx.Response(200, json=[1, 2])).get()
