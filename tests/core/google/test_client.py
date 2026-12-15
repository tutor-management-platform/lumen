import json
from urllib.parse import parse_qs

import httpx
import pytest

from lumen.core.errors import ExternalServiceError, InvalidGrantError
from lumen.core.google import GoogleClient

ACCESS_TOKEN = "ya29.access"
REFRESH_TOKEN = "1//0e-refresh"
SPACE = {"name": "spaces/jQCFfuBOdN5z", "meetingUri": "https://meet.google.com/abc-mnop-xyz"}


class GoogleStub:
    def __init__(self, answer: httpx.Response | Exception | None = None) -> None:
        self.answer = answer or httpx.Response(200, json=SPACE)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def google(stub: GoogleStub) -> GoogleClient:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(stub))
    return GoogleClient(http_client, "client-id", "client-secret")


class TestDownloadPhoto:
    async def test_returns_the_bytes_and_their_content_type(self):
        stub = GoogleStub(
            httpx.Response(200, headers={"content-type": "image/png"}, content=b"png-bytes")
        )

        photo = await google(stub).download_photo("https://lh3.googleusercontent.com/ada")

        assert photo == (b"png-bytes", "image/png")
        assert str(stub.requests[0].url) == "https://lh3.googleusercontent.com/ada"

    async def test_raises_when_google_refuses(self):
        with pytest.raises(ExternalServiceError):
            await google(GoogleStub(httpx.Response(404))).download_photo("https://lh3.test/a")


class TestCreateMeetSpace:
    async def test_posts_an_empty_space_to_the_meet_api(self):
        stub = GoogleStub()

        await google(stub).create_meet_space(ACCESS_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://meet.googleapis.com/v2/spaces"
        assert json.loads(request.content) == {}

    async def test_authorizes_as_the_user(self):
        stub = GoogleStub()

        await google(stub).create_meet_space(ACCESS_TOKEN)

        assert stub.requests[0].headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"

    async def test_returns_the_space(self):
        assert await google(GoogleStub()).create_meet_space(ACCESS_TOKEN) == SPACE


CALENDAR_ID = "lumen@group.calendar.google.com"
CALENDAR_URL = "https://www.googleapis.com/calendar/v3/calendars/lumen%40group.calendar.google.com"
EVENTS_URL = f"{CALENDAR_URL}/events"
EVENT = {"summary": "Past simple"}


class TestInsertCalendar:
    async def test_posts_the_calendar_with_its_time_zone(self):
        stub = GoogleStub(httpx.Response(200, json={"id": CALENDAR_ID}))

        await google(stub).insert_calendar(ACCESS_TOKEN, "Lumen", "Europe/Warsaw")

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://www.googleapis.com/calendar/v3/calendars"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert json.loads(request.content) == {"summary": "Lumen", "timeZone": "Europe/Warsaw"}

    async def test_returns_the_calendar(self):
        stub = GoogleStub(httpx.Response(200, json={"id": CALENDAR_ID}))

        assert await google(stub).insert_calendar(ACCESS_TOKEN, "Lumen", "UTC") == {
            "id": CALENDAR_ID
        }


class TestGetCalendar:
    async def test_gets_the_escaped_calendar(self):
        stub = GoogleStub(httpx.Response(200, json={"id": CALENDAR_ID}))

        await google(stub).get_calendar(ACCESS_TOKEN, CALENDAR_ID)

        request = stub.requests[0]
        assert request.method == "GET"
        assert str(request.url) == CALENDAR_URL
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"


class TestEvents:
    async def test_inserts_into_the_escaped_calendar(self):
        stub = GoogleStub(httpx.Response(200, json=EVENT))

        await google(stub).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == EVENTS_URL
        assert json.loads(request.content) == EVENT

    async def test_patches_the_event(self):
        stub = GoogleStub(httpx.Response(200, json=EVENT))

        await google(stub).patch_event(ACCESS_TOKEN, CALENDAR_ID, "abc123", EVENT)

        request = stub.requests[0]
        assert request.method == "PATCH"
        assert str(request.url) == f"{EVENTS_URL}/abc123"
        assert json.loads(request.content) == EVENT

    async def test_deletes_the_event(self):
        stub = GoogleStub(httpx.Response(204))

        await google(stub).delete_event(ACCESS_TOKEN, CALENDAR_ID, "abc123")

        request = stub.requests[0]
        assert request.method == "DELETE"
        assert str(request.url) == f"{EVENTS_URL}/abc123"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"


class TestRefreshAccessToken:
    async def test_posts_the_refresh_grant_with_the_app_credentials(self):
        stub = GoogleStub(httpx.Response(200, json={"access_token": "ya29.fresh"}))

        await google(stub).refresh_access_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://oauth2.googleapis.com/token"
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["refresh_token"],
            "refresh_token": [REFRESH_TOKEN],
            "client_id": ["client-id"],
            "client_secret": ["client-secret"],
        }

    async def test_sends_no_bearer_token(self):
        stub = GoogleStub(httpx.Response(200, json={"access_token": "ya29.fresh"}))

        await google(stub).refresh_access_token(REFRESH_TOKEN)

        assert "Authorization" not in stub.requests[0].headers

    async def test_returns_the_token_response(self):
        stub = GoogleStub(httpx.Response(200, json={"access_token": "ya29.fresh"}))

        assert await google(stub).refresh_access_token(REFRESH_TOKEN) == {
            "access_token": "ya29.fresh"
        }


class TestRevokeToken:
    async def test_posts_the_token_to_the_revocation_endpoint(self):
        stub = GoogleStub(httpx.Response(200))

        await google(stub).revoke_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://oauth2.googleapis.com/revoke"
        assert parse_qs(request.content.decode()) == {"token": [REFRESH_TOKEN]}

    async def test_keeps_the_token_out_of_the_url(self):
        stub = GoogleStub(httpx.Response(200))

        await google(stub).revoke_token(REFRESH_TOKEN)

        assert REFRESH_TOKEN not in str(stub.requests[0].url)

    async def test_accepts_an_empty_answer(self):
        await google(GoogleStub(httpx.Response(200, text=""))).revoke_token(REFRESH_TOKEN)

    async def test_reports_a_refused_revocation(self):
        stub = GoogleStub(httpx.Response(400, json={"error": "invalid_token"}))

        with pytest.raises(ExternalServiceError, match=r"answered 400 on POST .*/revoke"):
            await google(stub).revoke_token(REFRESH_TOKEN)

    async def test_keeps_the_token_out_of_the_error(self):
        stub = GoogleStub(httpx.Response(400, json={"error": "invalid_token"}))

        with pytest.raises(ExternalServiceError) as caught:
            await google(stub).revoke_token(REFRESH_TOKEN)

        assert REFRESH_TOKEN not in str(caught.value)


class TestFailures:
    async def test_reports_the_message_of_a_google_api_error(self):
        stub = GoogleStub(
            httpx.Response(
                403,
                json={"error": {"code": 403, "message": "Google Meet API has not been used."}},
            )
        )

        with pytest.raises(
            ExternalServiceError,
            match=r"Google answered 403 on POST https://meet\.googleapis\.com/v2/spaces: "
            r"Google Meet API has not been used\.",
        ):
            await google(stub).create_meet_space(ACCESS_TOKEN)

    async def test_reports_the_description_of_an_oauth_error(self):
        stub = GoogleStub(
            httpx.Response(
                400, json={"error": "invalid_grant", "error_description": "Token has been revoked."}
            )
        )

        with pytest.raises(ExternalServiceError, match=r"answered 400 .*: Token has been revoked"):
            await google(stub).refresh_access_token(REFRESH_TOKEN)

    async def test_falls_back_to_the_status_phrase(self):
        stub = GoogleStub(httpx.Response(502, text="<html>bad gateway</html>"))

        with pytest.raises(ExternalServiceError, match=r"answered 502 .*: Bad Gateway"):
            await google(stub).create_meet_space(ACCESS_TOKEN)

    @pytest.mark.parametrize(
        "error", [httpx.ConnectError("refused"), httpx.ReadTimeout("slow")], ids=["down", "slow"]
    )
    async def test_reports_an_unreachable_google(self, error):
        with pytest.raises(ExternalServiceError, match=r"unreachable on POST .*: "):
            await google(GoogleStub(error)).create_meet_space(ACCESS_TOKEN)

    @pytest.mark.parametrize(
        "response",
        [httpx.Response(200, text="<html>maintenance</html>"), httpx.Response(200, json=["x"])],
        ids=["not-json", "not-an-object"],
    )
    async def test_reports_an_unexpected_body(self, response):
        with pytest.raises(ExternalServiceError, match="unexpected body"):
            await google(GoogleStub(response)).create_meet_space(ACCESS_TOKEN)

    async def test_keeps_the_access_token_out_of_the_error(self):
        stub = GoogleStub(httpx.Response(401))

        with pytest.raises(ExternalServiceError) as caught:
            await google(stub).create_meet_space(ACCESS_TOKEN)

        assert ACCESS_TOKEN not in str(caught.value)

    async def test_keeps_the_refresh_token_out_of_the_error(self):
        stub = GoogleStub(httpx.Response(400, json={"error": "invalid_grant"}))

        with pytest.raises(ExternalServiceError) as caught:
            await google(stub).refresh_access_token(REFRESH_TOKEN)

        assert REFRESH_TOKEN not in str(caught.value)

    async def test_carries_the_status_code(self):
        stub = GoogleStub(httpx.Response(410, json={"error": {"message": "Resource deleted"}}))

        with pytest.raises(ExternalServiceError) as caught:
            await google(stub).patch_event(ACCESS_TOKEN, CALENDAR_ID, "abc123", EVENT)

        assert caught.value.status_code == 410

    async def test_tells_a_rejected_grant_apart(self):
        stub = GoogleStub(
            httpx.Response(
                400, json={"error": "invalid_grant", "error_description": "Token has been revoked."}
            )
        )

        with pytest.raises(InvalidGrantError):
            await google(stub).refresh_access_token(REFRESH_TOKEN)

    async def test_does_not_mistake_other_oauth_errors_for_a_rejected_grant(self):
        stub = GoogleStub(httpx.Response(401, json={"error": "invalid_client"}))

        with pytest.raises(ExternalServiceError) as caught:
            await google(stub).refresh_access_token(REFRESH_TOKEN)

        assert not isinstance(caught.value, InvalidGrantError)
