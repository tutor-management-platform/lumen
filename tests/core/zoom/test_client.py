import base64
import json
from urllib.parse import parse_qs

import httpx
import pytest

from lumen.core.zoom import ZoomClient
from lumen.shared.errors import InvalidGrantError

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
    # GIVEN an access token of a user
    # WHEN the profile of this user is read
    # THEN the request is sent with the token, and the profile is returned
    async def test_reads_the_user_as_the_user(self):
        stub = ZoomStub(httpx.Response(200, json={"id": "KDcuGIm1QgePTO8WbOqwIQ"}))

        me = await zoom(stub).get_me(ACCESS_TOKEN)

        request = stub.requests[0]
        assert request.method == "GET"
        assert str(request.url) == "https://api.zoom.us/v2/users/me"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert me == {"id": "KDcuGIm1QgePTO8WbOqwIQ"}


# GIVEN an access token of a user
# WHEN a meeting is created
# THEN a meeting without a fixed time is posted with this token, and the created one is returned
async def test_create_meeting_posts_one_without_a_fixed_time_as_the_user_and_returns_it():
    stub = ZoomStub()

    meeting = await zoom(stub).create_meeting(ACCESS_TOKEN)

    request = stub.requests[0]
    assert request.method == "POST"
    assert str(request.url) == "https://api.zoom.us/v2/users/me/meetings"
    assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
    assert json.loads(request.content) == {"type": 3}
    assert meeting == MEETING


class TestRefreshAccessToken:
    # GIVEN an app with a client secret and a refresh token
    # WHEN the access token is refreshed
    # THEN the app credentials are in the header, the token is in the body, the answer is returned
    async def test_posts_the_grant_with_basic_app_credentials_and_returns_the_body(self):
        stub = ZoomStub(httpx.Response(200, json={"access_token": "zoom-fresh"}))

        token = await zoom(stub).refresh_access_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert str(request.url) == "https://zoom.us/oauth/token"
        assert request.headers["Authorization"] == BASIC
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["refresh_token"],
            "refresh_token": [REFRESH_TOKEN],
        }
        assert token == {"access_token": "zoom-fresh"}

    # GIVEN a refresh token that Zoom no longer accepts
    # WHEN the access token is refreshed
    # THEN the error is a revoked grant and names Zoom and its reason
    async def test_names_zoom_and_its_reason_for_a_revoked_grant(self):
        stub = ZoomStub(
            httpx.Response(400, json={"reason": "Invalid Token!", "error": "invalid_grant"})
        )

        with pytest.raises(InvalidGrantError) as raised:
            await zoom(stub).refresh_access_token(REFRESH_TOKEN)

        assert str(raised.value) == (
            "Zoom answered 400 on POST https://zoom.us/oauth/token: Invalid Token!"
        )


class TestRevokeToken:
    # GIVEN an app with a client secret and a refresh token
    # WHEN the token is revoked
    # THEN the app credentials are in the header, and the token is in the body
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

    # GIVEN a public app without a client secret
    # WHEN the access token is refreshed
    # THEN the client id is in the body, and there is no authorization header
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

    # GIVEN a public app without a client secret
    # WHEN the token is revoked
    # THEN the client id is in the body, and there is no authorization header
    async def test_revokes_with_the_client_id_in_the_body_and_no_secret(self):
        stub = ZoomStub(httpx.Response(200, json={"status": "success"}))

        await self.public(stub).revoke_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert "Authorization" not in request.headers
        assert parse_qs(request.content.decode()) == {
            "token": [REFRESH_TOKEN],
            "client_id": ["zoom-public-id"],
        }
