import json
from urllib.parse import parse_qs

import httpx
import pytest

from lumen.core.google import GoogleClient
from lumen.shared.errors import ExternalServiceError, InvalidGrantError

ACCESS_TOKEN = "ya29.access"
REFRESH_TOKEN = "1//0e-refresh"
SPACE = {"name": "spaces/jQCFfuBOdN5z", "meetingUri": "https://meet.google.com/abc-mnop-xyz"}
CALENDAR_ID = "lumen@group.calendar.google.com"
CALENDAR_URL = "https://www.googleapis.com/calendar/v3/calendars/lumen%40group.calendar.google.com"
EVENTS_URL = f"{CALENDAR_URL}/events"
EVENT = {"summary": "Past simple"}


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
    # GIVEN a photo that Google returns
    # WHEN it is downloaded by its URL
    # THEN its bytes and content type are returned
    async def test_returns_the_bytes_and_their_content_type(self):
        stub = GoogleStub(
            httpx.Response(200, headers={"content-type": "image/png"}, content=b"png-bytes")
        )

        photo = await google(stub).download_photo("https://lh3.googleusercontent.com/ada")

        assert photo == (b"png-bytes", "image/png")
        assert str(stub.requests[0].url) == "https://lh3.googleusercontent.com/ada"

    # GIVEN a photo that Google does not find
    # WHEN it is downloaded
    # THEN an external service error is raised
    async def test_raises_when_google_refuses(self):
        with pytest.raises(ExternalServiceError):
            await google(GoogleStub(httpx.Response(404))).download_photo("https://lh3.test/a")


# GIVEN an access token of a user
# WHEN a Meet space is created
# THEN an empty space is posted with this token, and the created one is returned
async def test_create_meet_space_posts_an_empty_space_as_the_user_and_returns_it():
    stub = GoogleStub()

    space = await google(stub).create_meet_space(ACCESS_TOKEN)

    request = stub.requests[0]
    assert request.method == "POST"
    assert str(request.url) == "https://meet.googleapis.com/v2/spaces"
    assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
    assert json.loads(request.content) == {}
    assert space == SPACE


class TestCalendars:
    # GIVEN an access token of a user
    # WHEN a calendar is created with a name and a time zone
    # THEN both are posted with this token, and the created calendar is returned
    async def test_insert_calendar_posts_it_with_its_time_zone_and_returns_it(self):
        stub = GoogleStub(httpx.Response(200, json={"id": CALENDAR_ID}))

        calendar = await google(stub).insert_calendar(ACCESS_TOKEN, "Lumen", "Europe/Warsaw")

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://www.googleapis.com/calendar/v3/calendars"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"
        assert json.loads(request.content) == {"summary": "Lumen", "timeZone": "Europe/Warsaw"}
        assert calendar == {"id": CALENDAR_ID}

    # GIVEN a calendar id that contains an @ sign
    # WHEN the calendar is read
    # THEN the id is escaped in the path, and the token is sent
    async def test_get_calendar_reads_the_escaped_calendar(self):
        stub = GoogleStub(httpx.Response(200, json={"id": CALENDAR_ID}))

        await google(stub).get_calendar(ACCESS_TOKEN, CALENDAR_ID)

        request = stub.requests[0]
        assert request.method == "GET"
        assert str(request.url) == CALENDAR_URL
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"


class TestEvents:
    # GIVEN a calendar id that contains an @ sign
    # WHEN an event is inserted
    # THEN it is posted to the events of the escaped calendar
    async def test_inserts_into_the_escaped_calendar(self):
        stub = GoogleStub(httpx.Response(200, json=EVENT))

        await google(stub).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == EVENTS_URL
        assert json.loads(request.content) == EVENT

    # GIVEN an event in a calendar
    # WHEN it is changed
    # THEN the new fields are sent with PATCH to the path of this event
    async def test_patches_the_event(self):
        stub = GoogleStub(httpx.Response(200, json=EVENT))

        await google(stub).patch_event(ACCESS_TOKEN, CALENDAR_ID, "abc123", EVENT)

        request = stub.requests[0]
        assert request.method == "PATCH"
        assert str(request.url) == f"{EVENTS_URL}/abc123"
        assert json.loads(request.content) == EVENT

    # GIVEN an event in a calendar
    # WHEN it is deleted
    # THEN DELETE is sent to the path of this event with the token
    async def test_deletes_the_event(self):
        stub = GoogleStub(httpx.Response(204))

        await google(stub).delete_event(ACCESS_TOKEN, CALENDAR_ID, "abc123")

        request = stub.requests[0]
        assert request.method == "DELETE"
        assert str(request.url) == f"{EVENTS_URL}/abc123"
        assert request.headers["Authorization"] == f"Bearer {ACCESS_TOKEN}"


class TestTokens:
    # GIVEN a refresh token
    # WHEN the access token is refreshed
    # THEN the token and the app credentials are posted in the body, and the new token is returned
    async def test_refresh_posts_the_grant_with_the_app_credentials_and_returns_the_body(self):
        stub = GoogleStub(httpx.Response(200, json={"access_token": "ya29.fresh"}))

        token = await google(stub).refresh_access_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://oauth2.googleapis.com/token"
        assert "Authorization" not in request.headers
        assert parse_qs(request.content.decode()) == {
            "grant_type": ["refresh_token"],
            "refresh_token": [REFRESH_TOKEN],
            "client_id": ["client-id"],
            "client_secret": ["client-secret"],
        }
        assert token == {"access_token": "ya29.fresh"}

    # GIVEN a refresh token
    # WHEN it is revoked
    # THEN the token is sent in the body and not in the URL, and an empty answer is accepted
    async def test_revoke_posts_the_token_in_the_body_and_accepts_an_empty_answer(self):
        stub = GoogleStub(httpx.Response(200, text=""))

        await google(stub).revoke_token(REFRESH_TOKEN)

        request = stub.requests[0]
        assert request.method == "POST"
        assert str(request.url) == "https://oauth2.googleapis.com/revoke"
        assert parse_qs(request.content.decode()) == {"token": [REFRESH_TOKEN]}

    # GIVEN a refresh token that Google no longer accepts
    # WHEN the access token is refreshed
    # THEN the error names Google and its reason and does not contain the token
    async def test_names_google_when_it_refuses_and_keeps_the_token_out(self):
        stub = GoogleStub(
            httpx.Response(
                400, json={"error": "invalid_grant", "error_description": "Token has been revoked."}
            )
        )

        with pytest.raises(InvalidGrantError) as raised:
            await google(stub).refresh_access_token(REFRESH_TOKEN)

        assert str(raised.value) == (
            "Google answered 400 on POST https://oauth2.googleapis.com/token: "
            "Token has been revoked."
        )
        assert REFRESH_TOKEN not in str(raised.value)
