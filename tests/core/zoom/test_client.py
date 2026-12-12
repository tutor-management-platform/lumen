import base64
import json
from urllib.parse import parse_qs

import httpx
import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.core.zoom import ZoomClient

ACCESS_TOKEN = "zoom-access"
REFRESH_TOKEN = "zoom-refresh"
MEETING = {"id": 85746065432, "join_url": "https://us05web.zoom.us/j/85746065432?pwd=abc"}
BASIC = "Basic " + base64.b64encode(b"zoom-client-id:zoom-client-secret").decode()


class ZoomStub:
    def __init__(self, answer: httpx.Response | Exception | None = None) -> None:
        self.answer = answer or httpx.Response(201, json=MEETING)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def zoom(stub: ZoomStub) -> ZoomClient:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(stub))
    return ZoomClient(http_client, "zoom-client-id", "zoom-client-secret")


class TestGetMe:
    async def test_reads_the_user_as_the_user(self):
        stub = ZoomStub(httpx.Response(200, json={"id": "KDcuGIm1QgePTO8WbOqwIQ"}))

        me = await zoom(stub).get_me(ACCESS_TOKEN)

        request = stub.requests[0]
        assert request.method == "GET"
        assert str(request.url) == "https://api.zoom.us/v2/users/me"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert me == {"id": "KDcuGIm1QgePTO8WbOqwIQ"}


class TestCreateMeeting:
    async def test_posts_a_meeting_without_a_fixed_time(self):
        stub = ZoomStub()

        await zoom(stub).create_meeting(ACCESS_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://api.zoom.us/v2/users/me/meetings"
        assert json.loads(request.content) == {"type": 3}

    async def test_authorizes_as_the_user(self):
        stub = ZoomStub()

        await zoom(stub).create_meeting(ACCESS_TOKEN)

        assert stub.requests[0].headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"

    async def test_returns_the_meeting(self):
        assert await zoom(ZoomStub()).create_meeting(ACCESS_TOKEN) == MEETING


class TestRefreshAccessToken:
    async def test_posts_the_refresh_grant_with_basic_app_credentials(self):
        stub = ZoomStub(httpx.Response(200, json={"access_token": "zoom-fresh"}))

        await zoom(stub).refresh_access_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert str(request.url) == "https://zoom.us/oauth/token"
        assert request.headers["Authorization"] == BASIC
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["refresh_token"],
            "refresh_token": [REFRESH_TOKEN],
        }

    async def test_returns_the_token_body(self):
        stub = ZoomStub(httpx.Response(200, json={"access_token": "zoom-fresh"}))

        assert await zoom(stub).refresh_access_token(REFRESH_TOKEN) == {
            "access_token": "zoom-fresh"
        }

    async def test_reports_a_revoked_grant(self):
        stub = ZoomStub(
            httpx.Response(400, json={"reason": "Invalid Token!", "error": "invalid_grant"})
        )

        with pytest.raises(InvalidGrantError, match="Invalid Token!"):
            await zoom(stub).refresh_access_token(REFRESH_TOKEN)


class TestRevokeToken:
    async def test_posts_the_token_with_basic_app_credentials(self):
        stub = ZoomStub(httpx.Response(200, json={"status": "success"}))

        await zoom(stub).revoke_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert str(request.url) == "https://zoom.us/oauth/revoke"
        assert request.headers["Authorization"] == BASIC
        assert parse_qs(request.content.decode()) == {"token": [REFRESH_TOKEN]}


class TestPublicClient:
    def public(self, stub: ZoomStub) -> ZoomClient:
        http_client = httpx.AsyncClient(transport=httpx.MockTransport(stub))
        return ZoomClient(http_client, "zoom-public-id", "")

    async def test_refreshes_with_the_client_id_in_the_body_and_no_secret(self):
        stub = ZoomStub(httpx.Response(200, json={"access_token": "zoom-fresh"}))

        await self.public(stub).refresh_access_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert "Authorization" not in request.headers
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["refresh_token"],
            "refresh_token": [REFRESH_TOKEN],
            "client_id": ["zoom-public-id"],
        }

    async def test_revokes_with_the_client_id_in_the_body_and_no_secret(self):
        stub = ZoomStub(httpx.Response(200, json={"status": "success"}))

        await self.public(stub).revoke_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert "Authorization" not in request.headers
        assert parse_qs(request.content.decode()) == {
            "token": [REFRESH_TOKEN],
            "client_id": ["zoom-public-id"],
        }


class TestFailures:
    async def test_names_zoom_and_its_message_on_an_api_error(self):
        stub = ZoomStub(httpx.Response(400, json={"code": 3161, "message": "Hosting not allowed"}))

        with pytest.raises(ExternalServiceError) as raised:
            await zoom(stub).create_meeting(ACCESS_TOKEN)

        assert str(raised.value) == (
            "Zoom answered 400 on POST https://api.zoom.us/v2/users/me/meetings: "
            "Hosting not allowed"
        )
        assert not isinstance(raised.value, InvalidGrantError)

    async def test_reports_an_unreachable_zoom(self):
        stub = ZoomStub(httpx.ConnectError("refused"))

        with pytest.raises(ExternalServiceError, match="Zoom is unreachable"):
            await zoom(stub).create_meeting(ACCESS_TOKEN)

    async def test_reports_a_body_that_is_not_json(self):
        stub = ZoomStub(httpx.Response(200, text="<html>"))

        with pytest.raises(ExternalServiceError, match="Zoom returned an unexpected body"):
            await zoom(stub).create_meeting(ACCESS_TOKEN)
