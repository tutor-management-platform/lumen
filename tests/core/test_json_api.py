import base64
from typing import Any

import httpx
import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.core.json_api import JsonApiClient

SECRET = "ya29.secret-token"


class AcmeClient(JsonApiClient):
    service = "Acme"

    async def get(self, **auth: Any) -> dict[str, Any]:
        return await self._request("GET", "https://acme.test/thing", **auth)

    async def post(self, data: dict[str, str]) -> dict[str, Any]:
        return await self._request("POST", "https://acme.test/thing", data=data)


def acme(
    answer: httpx.Response | Exception, requests: list[httpx.Request] | None = None
) -> AcmeClient:
    def handle(request: httpx.Request) -> httpx.Response:
        if requests is not None:
            requests.append(request)
        if isinstance(answer, Exception):
            raise answer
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
        ("answer", "message"),
        [
            (
                httpx.Response(400, json={"error": {"message": "quota exceeded"}}),
                "answered 400 on GET https://acme.test/thing: quota exceeded",
            ),
            (
                httpx.Response(400, json={"error": "access_denied", "error_description": "no"}),
                "answered 400 on GET https://acme.test/thing: no",
            ),
            (
                httpx.Response(400, json={"error": "access_denied", "reason": "Invalid client"}),
                "answered 400 on GET https://acme.test/thing: Invalid client",
            ),
            (
                httpx.Response(400, json={"code": 124, "message": "Invalid access token."}),
                "answered 400 on GET https://acme.test/thing: Invalid access token.",
            ),
            (
                httpx.Response(400, json={"code": 124}),
                "answered 400 on GET https://acme.test/thing: Bad Request",
            ),
            (
                httpx.Response(502, text="<html>bad gateway</html>"),
                "answered 502 on GET https://acme.test/thing: Bad Gateway",
            ),
            (httpx.ConnectError("refused"), "is unreachable on GET https://acme.test/thing: "),
            (httpx.ReadTimeout("slow"), "is unreachable on GET https://acme.test/thing: "),
            (httpx.Response(200, json=[1, 2]), "returned an unexpected body on GET"),
            (httpx.Response(200, text="<html>"), "returned an unexpected body on GET"),
        ],
        ids=[
            "google-api",
            "oauth-description",
            "oauth-reason",
            "zoom-api",
            "no-message",
            "not-json",
            "unreachable-down",
            "unreachable-slow",
            "body-not-object",
            "body-not-json",
        ],
    )
    async def test_shapes_a_provider_failure(self, answer, message):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(answer).get(bearer=SECRET)

        assert str(raised.value).startswith(f"Acme {message}")
        assert SECRET not in str(raised.value)

    async def test_carries_the_status_code(self):
        answer = httpx.Response(410, json={"error": {"message": "Resource deleted"}})

        with pytest.raises(ExternalServiceError) as raised:
            await acme(answer).get()

        assert raised.value.status_code == 410

    @pytest.mark.parametrize(
        ("error", "revoked"),
        [("invalid_grant", True), ("invalid_client", False)],
        ids=["invalid-grant", "other"],
    )
    async def test_tells_a_revoked_grant_apart(self, error, revoked):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(httpx.Response(400, json={"error": error})).get()

        assert isinstance(raised.value, InvalidGrantError) is revoked

    async def test_keeps_a_posted_secret_out_of_the_error(self):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(httpx.Response(400, json={"error": "invalid_grant"})).post({"token": SECRET})

        assert SECRET not in str(raised.value)
