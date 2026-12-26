import base64
from typing import Any

import httpx
import pytest

from lumen.core.json_api import JsonApiClient
from lumen.shared.errors import ExternalServiceError, InvalidGrantError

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
    # GIVEN an access token
    # WHEN a request is sent with it
    # THEN it is in the header as a bearer token
    async def test_sends_a_bearer_token(self):
        requests: list[httpx.Request] = []

        await acme(httpx.Response(200, json={}), requests).get(bearer="token")

        assert requests[0].headers["Authorization"] == "Bearer token"

    # GIVEN an app id and its secret
    # WHEN a request is sent with them
    # THEN they are in the header as basic credentials
    async def test_sends_basic_app_credentials(self):
        requests: list[httpx.Request] = []

        await acme(httpx.Response(200, json={}), requests).get(basic=("id", "secret"))

        assert (
            requests[0].headers["Authorization"]
            == "Basic " + base64.b64encode(b"id:secret").decode()
        )


class TestErrors:
    # GIVEN a provider that answers with an error, sends an unexpected body or cannot be reached
    # WHEN a request is sent
    # THEN the error names the provider, the request and the reason, but not the token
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

    # GIVEN a provider that answers 410
    # WHEN a request is sent
    # THEN the error has this status code
    async def test_carries_the_status_code(self):
        answer = httpx.Response(410, json={"error": {"message": "Resource deleted"}})

        with pytest.raises(ExternalServiceError) as raised:
            await acme(answer).get()

        assert raised.value.status_code == 410

    # GIVEN a provider that answers with the error "invalid_grant" or with a different one
    # WHEN a request is sent
    # THEN only "invalid_grant" is reported as a revoked grant
    @pytest.mark.parametrize(
        ("error", "revoked"),
        [("invalid_grant", True), ("invalid_client", False)],
        ids=["invalid-grant", "other"],
    )
    async def test_tells_a_revoked_grant_apart(self, error, revoked):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(httpx.Response(400, json={"error": error})).get()

        assert isinstance(raised.value, InvalidGrantError) is revoked

    # GIVEN a provider that refuses a posted token
    # WHEN the request is sent
    # THEN the error does not contain the token
    async def test_keeps_a_posted_secret_out_of_the_error(self):
        with pytest.raises(ExternalServiceError) as raised:
            await acme(httpx.Response(400, json={"error": "invalid_grant"})).post({"token": SECRET})

        assert SECRET not in str(raised.value)
