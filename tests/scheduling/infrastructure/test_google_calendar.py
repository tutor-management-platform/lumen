import json
from datetime import UTC, datetime

import httpx
import pytest

from lumen.core.errors import ExternalServiceError
from lumen.core.google import GoogleClient
from lumen.scheduling.application.ports import CalendarEvent, CalendarNotFoundError
from lumen.scheduling.infrastructure.google_calendar import GoogleCalendarProvider

ACCESS_TOKEN = "ya29.access"
CALENDAR_ID = "lumen@group.calendar.google.com"
EVENT = CalendarEvent(
    id="0193a1b2c3d4e5f60718293a4b5c6d7e",
    summary="Past simple",
    description="Bring the workbook",
    location="https://meet.google.com/abc-mnop-xyz",
    start=datetime(2026, 9, 1, 17, 0, tzinfo=UTC),
    end=datetime(2026, 9, 1, 18, 0, tzinfo=UTC),
)
FIELDS = {
    "summary": "Past simple",
    "description": "Bring the workbook",
    "location": "https://meet.google.com/abc-mnop-xyz",
    "start": {"dateTime": "2026-09-01T17:00:00+00:00"},
    "end": {"dateTime": "2026-09-01T18:00:00+00:00"},
}


class GoogleStub:
    def __init__(self, *statuses: int, body: dict[str, object] | None = None) -> None:
        self.statuses = list(statuses) or [200]
        self.body = body if body is not None else {}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        status = self.statuses[min(len(self.requests), len(self.statuses)) - 1]
        return httpx.Response(status, json=self.body)

    @property
    def sent(self) -> dict[str, object]:
        body: dict[str, object] = json.loads(self.requests[0].content)
        return body


def provider(stub: GoogleStub) -> GoogleCalendarProvider:
    http_client = httpx.AsyncClient(transport=httpx.MockTransport(stub))
    return GoogleCalendarProvider(GoogleClient(http_client, "client-id", "client-secret"))


class TestCreateCalendar:
    async def test_returns_the_new_calendar_id(self):
        stub = GoogleStub(body={"id": CALENDAR_ID, "summary": "Lumen"})

        calendar_id = await provider(stub).create_calendar(ACCESS_TOKEN, "Lumen", "Europe/Warsaw")

        assert calendar_id == CALENDAR_ID
        assert stub.sent == {"summary": "Lumen", "timeZone": "Europe/Warsaw"}

    async def test_reports_a_calendar_without_an_id(self):
        with pytest.raises(ExternalServiceError):
            await provider(GoogleStub(body={"summary": "Lumen"})).create_calendar(
                ACCESS_TOKEN, "Lumen", "UTC"
            )


class TestInsertEvent:
    async def test_sends_the_event_under_its_own_id(self):
        stub = GoogleStub()

        await provider(stub).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        assert stub.requests[0].method == "POST"
        assert stub.sent == {"id": EVENT.id, **FIELDS}

    async def test_restores_an_event_whose_id_is_taken(self):
        stub = GoogleStub(409, 200)

        await provider(stub).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        patch = stub.requests[1]
        assert patch.method == "PATCH"
        assert patch.url.path.endswith(f"/events/{EVENT.id}")
        assert json.loads(patch.content) == FIELDS | {"status": "confirmed"}

    async def test_reports_a_missing_calendar(self):
        with pytest.raises(CalendarNotFoundError):
            await provider(GoogleStub(404)).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

    async def test_raises_any_other_failure(self):
        with pytest.raises(ExternalServiceError):
            await provider(GoogleStub(503)).insert_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)


class TestUpdateEvent:
    async def test_leaves_the_status_alone(self):
        stub = GoogleStub()

        await provider(stub).update_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        assert stub.requests[0].method == "PATCH"
        assert stub.sent == FIELDS

    async def test_leaves_a_deleted_event_alone(self):
        stub = GoogleStub(410, body={"error": {"message": "Resource has been deleted"}})

        await provider(stub).update_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        assert len(stub.requests) == 1

    async def test_leaves_a_missing_event_of_a_live_calendar_alone(self):
        stub = GoogleStub(404, 200)

        await provider(stub).update_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

        lookup = stub.requests[1]
        assert lookup.method == "GET"
        assert lookup.url.path.endswith("/calendars/lumen@group.calendar.google.com")

    async def test_reports_a_missing_calendar(self):
        with pytest.raises(CalendarNotFoundError):
            await provider(GoogleStub(404, 404)).update_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)

    async def test_raises_any_other_failure(self):
        with pytest.raises(ExternalServiceError):
            await provider(GoogleStub(500)).update_event(ACCESS_TOKEN, CALENDAR_ID, EVENT)


class TestDeleteEvent:
    async def test_deletes_the_event(self):
        stub = GoogleStub(204)

        await provider(stub).delete_event(ACCESS_TOKEN, CALENDAR_ID, EVENT.id)

        assert stub.requests[0].method == "DELETE"

    @pytest.mark.parametrize("status", [404, 410])
    async def test_accepts_an_event_that_is_already_gone(self, status):
        await provider(
            GoogleStub(status, body={"error": {"message": "Resource has been deleted"}})
        ).delete_event(ACCESS_TOKEN, CALENDAR_ID, EVENT.id)

    async def test_raises_any_other_failure(self):
        with pytest.raises(ExternalServiceError):
            await provider(GoogleStub(403)).delete_event(ACCESS_TOKEN, CALENDAR_ID, EVENT.id)
