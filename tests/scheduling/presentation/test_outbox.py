import json
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
import pytest
import sqlalchemy as sa
from dateutil.rrule import rrulestr
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.responses import RedirectResponse

from lumen.core.config import get_settings
from lumen.core.db.session import get_engine, get_session_factory
from lumen.core.google import GoogleClient
from lumen.core.outbox import OutboxRelay, SqlAlchemyOutbox
from lumen.identity.application.oauth import IntegrationPermissionsChanged, OAuthUserInfo
from lumen.identity.domain.oauth import OAuthConnection, OAuthProvider
from lumen.identity.infrastructure.repositories import SqlAlchemyOAuthConnectionRepository
from lumen.identity.infrastructure.security import FernetTokenEncryptor
from lumen.identity.presentation.dependencies.adapters import (
    get_google_oauth_client,
    get_zoom_oauth_client,
)
from lumen.scheduling.domain.recurrence import Weekday
from lumen.scheduling.presentation.outbox import outbox_handlers
from lumen.shared.domain.mixins import utcnow

SIGN_IN_SCOPE = "openid email profile"
CALENDAR_SCOPE = f"{SIGN_IN_SCOPE} https://www.googleapis.com/auth/calendar.app.created"
CALENDAR_ID = "lumen@group.calendar.google.com"
NEW_CALENDAR_ID = "fresh@group.calendar.google.com"


class GoogleCalendarStub:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.calendar_id: str | None = None
        self.account: str | None = None
        self.events: dict[str, dict] = {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.url.path == "/calendar/v3/calendars":
            self.calendar_id = (CALENDAR_ID, NEW_CALENDAR_ID)[len(self.created_calendars) - 1]
            self.account = request.headers["authorization"]
            self.events = {}
            return httpx.Response(200, json={"id": self.calendar_id, **json.loads(request.content)})
        calendar = (request.url.path.split("/")[4], request.headers["authorization"])
        if calendar != (self.calendar_id, self.account):
            return httpx.Response(404, json={"error": {"message": "Not Found"}})
        if request.method == "GET":
            return httpx.Response(200, json={"id": self.calendar_id})
        event_id = request.url.path.rsplit("/", 1)[1]
        if request.method == "POST":
            event = json.loads(request.content)
            self.events[event["id"]] = event
            return httpx.Response(200, json=event)
        if event_id not in self.events:
            return httpx.Response(404, json={"error": {"message": "Not Found"}})
        if request.method == "PATCH":
            self.events[event_id] |= json.loads(request.content)
            return httpx.Response(200, json=self.events[event_id])
        del self.events[event_id]
        return httpx.Response(204)

    def calls(self, method: str) -> list[httpx.Request]:
        return [request for request in self.requests if request.method == method]

    def delete_calendar(self) -> None:
        self.calendar_id = None
        self.events = {}

    @property
    def created_calendars(self) -> list[httpx.Request]:
        return [r for r in self.calls("POST") if r.url.path == "/calendar/v3/calendars"]


@pytest.fixture
def google_calendar() -> GoogleCalendarStub:
    return GoogleCalendarStub()


@pytest.fixture
def relay(client, google_calendar) -> OutboxRelay:
    google = GoogleClient(
        httpx.AsyncClient(transport=httpx.MockTransport(google_calendar)), "client-id", "secret"
    )
    handlers = outbox_handlers(google, get_settings())
    return OutboxRelay(get_session_factory(), handlers, timedelta(minutes=5))


@pytest.fixture
async def user_id(client, signed_in) -> UUID:
    return UUID((await client.get("/api/v1/users/me")).json()["data"]["id"])


@pytest.fixture
async def calendar_connected(user_id, test_env) -> None:
    encryptor = FernetTokenEncryptor(test_env["OAUTH_TOKEN_ENCRYPTION_KEY"])
    async with AsyncSession(get_engine()) as session:
        await SqlAlchemyOAuthConnectionRepository(session, encryptor).create(
            OAuthConnection(
                user_id=user_id,
                provider=OAuthProvider.GOOGLE,
                provider_user_id="108371829371",
                access_token="ya29.access",
                refresh_token="1//0e-refresh",
                token_expires_at=utcnow() + timedelta(hours=1),
                scope=CALENDAR_SCOPE,
            )
        )
        await session.commit()


@pytest.fixture
async def lesson(client, signed_in) -> dict:
    start = (utcnow() + timedelta(days=1)).isoformat()
    response = await client.post(
        "/api/v1/lessons",
        json={"title": "Past simple", "scheduledStart": start, "durationMinutes": 60},
    )
    assert response.status_code == 201
    return response.json()["data"]


@pytest.fixture
def permissions_changed(user_id):
    async def announce(provider: OAuthProvider = OAuthProvider.GOOGLE) -> None:
        async with AsyncSession(get_engine()) as session:
            await SqlAlchemyOutbox(session).enqueue(
                uuid4(), IntegrationPermissionsChanged(user_id=user_id, provider=provider)
            )
            await session.commit()

    return announce


@pytest.fixture
async def synced(relay, calendar_connected, lesson, permissions_changed) -> None:
    await permissions_changed()
    await relay()


@pytest.fixture
def series_payload() -> dict:
    next_lesson = utcnow().date() + timedelta(days=3)
    return {
        "title": "Grammar",
        "weekdays": [list(Weekday)[next_lesson.weekday()]],
        "intervalWeeks": 1,
        "startTime": "12:00",
        "firstDate": (next_lesson - timedelta(weeks=2)).isoformat(),
        "lessonCount": 5,
        "durationMinutes": 60,
    }


@pytest.fixture
async def series(client, signed_in, series_payload) -> dict:
    response = await client.post("/api/v1/lessons/series", json=series_payload)
    assert response.status_code == 201
    return response.json()["data"]


@pytest.fixture
async def synced_series(series, synced) -> dict:
    return series


@pytest.fixture
def new_google_account(app, signed_in):
    def grants(scope: str) -> None:
        class FakeClient:
            async def start_consent(self, request, redirect_uri, scope):
                return RedirectResponse(redirect_uri)

            async def complete(self, request):
                return OAuthUserInfo(
                    provider=OAuthProvider.GOOGLE,
                    provider_user_id="new-google-sub",
                    email=signed_in["email"],
                    access_token="ya29.new-account",
                    token_expires_at=utcnow() + timedelta(hours=1),
                    scope=scope,
                )

        app.dependency_overrides[get_google_oauth_client] = FakeClient

    return grants


@pytest.fixture
def zoom_account(app) -> None:
    class FakeClient:
        async def start_consent(self, request, redirect_uri, scope):
            return RedirectResponse(redirect_uri)

        async def complete(self, request):
            return OAuthUserInfo(
                provider=OAuthProvider.ZOOM,
                provider_user_id="zoom-user",
                email="ada@zoom.example",
                access_token="zoom-access",
                token_expires_at=utcnow() + timedelta(hours=1),
                scope="user:read:user meeting:write:meeting",
            )

    app.dependency_overrides[get_zoom_oauth_client] = FakeClient


async def scalar(query: str) -> object:
    async with get_engine().begin() as connection:
        return (await connection.execute(sa.text(query))).scalar_one_or_none()


async def grant_scope(scope: str) -> None:
    async with get_engine().begin() as connection:
        await connection.execute(
            sa.text("UPDATE oauth_connection SET scope = :scope"), {"scope": scope}
        )


async def open_messages() -> object:
    return await scalar("SELECT count(*) FROM outbox WHERE status IN ('PENDING', 'PROCESSING')")


def event_id(owner: dict) -> str:
    return UUID(owner["id"]).hex


async def lessons_around_now(client) -> list[dict]:
    response = await client.get(
        "/api/v1/lessons",
        params={
            "from": (utcnow() - timedelta(days=30)).isoformat(),
            "to": (utcnow() + timedelta(days=30)).isoformat(),
        },
    )
    return response.json()["data"]


async def upcoming_lessons(client, series: dict) -> list[dict]:
    return [
        lesson
        for lesson in await lessons_around_now(client)
        if lesson["seriesId"] == series["id"] and lesson["status"] == "SCHEDULED"
    ]


def days_later(lesson: dict, days: int) -> str:
    return (datetime.fromisoformat(lesson["scheduledStart"]) + timedelta(days=days)).isoformat()


async def move_one_lesson(client, series: dict) -> dict:
    [_, lesson, _] = await upcoming_lessons(client, series)
    response = await client.patch(
        f"/api/v1/lessons/{lesson['id']}", json={"scheduledStart": days_later(lesson, 2)}
    )
    return response.json()["data"]


def shown_in_google(google_calendar: GoogleCalendarStub) -> list[tuple[datetime, timedelta, str]]:
    shown = []
    for event in google_calendar.events.values():
        start = datetime.fromisoformat(event["start"]["dateTime"])
        duration = datetime.fromisoformat(event["end"]["dateTime"]) - start
        starts = [start]
        if "recurrence" in event:
            local_start = start.astimezone(ZoneInfo(event["start"]["timeZone"]))
            starts = rrulestr("\n".join(event["recurrence"]), dtstart=local_start, tzids=ZoneInfo)
        shown += [(item, duration, event["summary"]) for item in starts]
    return sorted(shown)


async def shown_in_lumen(client) -> list[tuple[datetime, timedelta, str]]:
    return [
        (
            datetime.fromisoformat(lesson["scheduledStart"]),
            timedelta(minutes=lesson["durationMinutes"]),
            lesson["title"],
        )
        for lesson in await lessons_around_now(client)
        if lesson["status"] != "CANCELLED"
    ]


class TestFirstSync:
    # GIVEN a tutor who gave access to the calendar
    # WHEN the outbox is processed
    # THEN a calendar named Lumen is created in the time zone of the tutor and is active
    async def test_creates_the_lumen_calendar(
        self, relay, google_calendar, calendar_connected, lesson, permissions_changed
    ):
        await permissions_changed()

        await relay()

        created = google_calendar.requests[0]
        assert json.loads(created.content) == {"summary": "Lumen", "timeZone": "Europe/Warsaw"}
        assert await scalar("SELECT calendar_id FROM calendar_sync WHERE active") == CALENDAR_ID

    # GIVEN a tutor with an upcoming lesson who gave access to the calendar
    # WHEN the outbox is processed
    # THEN the lesson is in the calendar, and no messages are left
    async def test_sends_the_upcoming_lessons(self, google_calendar, synced, lesson):
        assert google_calendar.events[event_id(lesson)]["summary"] == "Past simple"
        assert await open_messages() == 0

    # GIVEN a standalone lesson, and a weekly series with one lesson moved by hand
    # WHEN the tutor gives access to the calendar and the outbox is processed
    # THEN the series is one event, the other two lessons have their own, and all dates match
    async def test_sends_a_series_as_one_event(
        self,
        relay,
        google_calendar,
        calendar_connected,
        permissions_changed,
        client,
        lesson,
        series,
    ):
        moved = await move_one_lesson(client, series)
        await permissions_changed()

        await relay()

        assert set(google_calendar.events) == {event_id(series), event_id(moved), event_id(lesson)}
        assert shown_in_google(google_calendar) == await shown_in_lumen(client)
        assert await open_messages() == 0

    # GIVEN a tutor with a lesson who gave no access to the calendar
    # WHEN the outbox is processed
    # THEN Google is not called, and no sync is stored
    async def test_skips_a_tutor_without_calendar_access(
        self, relay, google_calendar, lesson, permissions_changed
    ):
        await permissions_changed()

        await relay()

        assert google_calendar.requests == []
        assert await scalar("SELECT count(*) FROM calendar_sync") == 0

    # GIVEN a tutor with access to the calendar
    # WHEN the permissions of Zoom change and the outbox is processed
    # THEN Google is not called, and no messages are left
    async def test_ignores_a_change_of_another_provider(
        self, relay, google_calendar, calendar_connected, permissions_changed
    ):
        await permissions_changed(OAuthProvider.ZOOM)

        await relay()

        assert google_calendar.requests == []
        assert await scalar("SELECT count(*) FROM calendar_sync") == 0
        assert await open_messages() == 0

    # GIVEN a tutor with an upcoming lesson
    # WHEN the tutor connects Google and Zoom one after the other before the outbox is processed
    # THEN the lesson is in the calendar whatever the order, and no messages are left
    @pytest.mark.parametrize("providers", [("GOOGLE", "ZOOM"), ("ZOOM", "GOOGLE")], ids="-".join)
    async def test_sets_up_the_calendar_when_zoom_is_connected_too(
        self, relay, google_calendar, client, lesson, new_google_account, zoom_account, providers
    ):
        new_google_account(CALENDAR_SCOPE)
        for provider in providers:
            await client.get(f"/api/v1/integrations/{provider}/connect")
            await client.get(f"/api/v1/integrations/{provider}/callback")

        await relay()

        assert google_calendar.events[event_id(lesson)]["summary"] == "Past simple"
        assert await open_messages() == 0

    # GIVEN a tutor who gave access to the calendar
    # WHEN the message about it is handled
    # THEN Google is not called yet, and a separate message to set up the calendar waits
    async def test_leaves_the_set_up_to_a_calendar_task(
        self, relay, google_calendar, calendar_connected, permissions_changed, user_id
    ):
        await permissions_changed()

        await relay.relay_next()

        assert google_calendar.requests == []
        pending = await scalar(
            "SELECT type || ':' || aggregate_id FROM outbox WHERE status = 'PENDING'"
        )
        assert pending == f"SetUpCalendar:{user_id}"


class TestLaterChanges:
    # GIVEN a lesson in the calendar
    # WHEN the tutor changes its title and the outbox is processed
    # THEN its event has the new title
    async def test_updates_the_event_of_an_edited_lesson(
        self, relay, google_calendar, synced, client, lesson
    ):
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Present perfect"})

        await relay()

        assert len(google_calendar.calls("PATCH")) == 1
        assert google_calendar.events[event_id(lesson)]["summary"] == "Present perfect"

    # GIVEN a lesson in the calendar
    # WHEN the tutor deletes it and the outbox is processed
    # THEN its event is removed
    async def test_removes_the_event_of_a_deleted_lesson(
        self, relay, google_calendar, synced, client, lesson
    ):
        await client.delete(f"/api/v1/lessons/{lesson['id']}")

        await relay()

        assert event_id(lesson) not in google_calendar.events

    # GIVEN a lesson in the calendar
    # WHEN the tutor cancels it and the outbox is processed
    # THEN its event is removed
    async def test_removes_the_event_of_a_cancelled_lesson(
        self, relay, google_calendar, synced, client, lesson
    ):
        await client.patch(
            f"/api/v1/lessons/{lesson['id']}/status",
            json={"status": "CANCELLED", "chargeable": False},
        )

        await relay()

        assert event_id(lesson) not in google_calendar.events

    # GIVEN a lesson in the calendar and no changes since
    # WHEN the outbox is processed again
    # THEN Google is not called
    async def test_leaves_google_alone_when_nothing_changed(self, relay, google_calendar, synced):
        sent = len(google_calendar.requests)

        await relay()

        assert len(google_calendar.requests) == sent


class TestSeriesChanges:
    # GIVEN a tutor with a synced calendar
    # WHEN the tutor creates a series and the outbox is processed
    # THEN one recurring event shows all its lessons
    async def test_adds_one_event_for_a_new_series(
        self, relay, google_calendar, synced, client, lesson, series_payload
    ):
        response = await client.post("/api/v1/lessons/series", json=series_payload)

        await relay()

        series = response.json()["data"]
        assert set(google_calendar.events) == {event_id(series), event_id(lesson)}
        assert shown_in_google(google_calendar) == await shown_in_lumen(client)

    # GIVEN a series in the calendar
    # WHEN the tutor moves one of its lessons and the outbox is processed
    # THEN the lesson has its own event, and the series no longer shows it on the old date
    async def test_gives_a_moved_lesson_its_own_event(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        moved = await move_one_lesson(client, synced_series)

        await relay()

        assert set(google_calendar.events) == {
            event_id(synced_series),
            event_id(moved),
            event_id(lesson),
        }
        assert shown_in_google(google_calendar) == await shown_in_lumen(client)

    # GIVEN a series in the calendar
    # WHEN the tutor cancels or deletes a lesson, or deletes it with the following ones
    # THEN no lesson gets its own event, and the series shows the lessons that are left
    @pytest.mark.parametrize(
        ("method", "suffix", "body"),
        [
            ("PATCH", "/status", {"status": "CANCELLED", "chargeable": False}),
            ("DELETE", "", None),
            ("DELETE", "?scope=following", None),
        ],
        ids=["cancel", "delete", "delete-following"],
    )
    async def test_changes_only_the_event_of_the_series(
        self, relay, google_calendar, synced_series, client, lesson, method, suffix, body
    ):
        [_, changed, _] = await upcoming_lessons(client, synced_series)
        response = await client.request(
            method, f"/api/v1/lessons/{changed['id']}{suffix}", json=body
        )
        assert response.is_success

        await relay()

        assert set(google_calendar.events) == {event_id(synced_series), event_id(lesson)}
        assert shown_in_google(google_calendar) == await shown_in_lumen(client)
        assert await open_messages() == 0

    # GIVEN a series in the calendar
    # WHEN the tutor renames and moves a lesson with the following ones, and the outbox is processed
    # THEN there are two recurring events, and no lesson is shown twice
    async def test_splits_the_event_of_a_split_series(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        [_, changed, _] = await upcoming_lessons(client, synced_series)
        await client.patch(
            f"/api/v1/lessons/{changed['id']}?scope=following",
            json={"title": "Reading", "scheduledStart": days_later(changed, 1)},
        )

        await relay()

        earlier, later = (await client.get("/api/v1/lessons/series")).json()["data"]
        assert set(google_calendar.events) == {
            event_id(earlier),
            event_id(later),
            event_id(lesson),
        }
        assert shown_in_google(google_calendar) == await shown_in_lumen(client)

    # GIVEN a series in the calendar, with lessons that already took place
    # WHEN the tutor changes the time of the series and the outbox is processed
    # THEN the past lessons are shown at the old time, and the upcoming ones at the new time
    async def test_changes_the_time_of_the_upcoming_lessons(
        self, relay, google_calendar, synced_series, client
    ):
        await client.patch(
            f"/api/v1/lessons/series/{synced_series['id']}", json={"startTime": "15:00"}
        )

        await relay()

        shown = shown_in_google(google_calendar)
        assert shown == await shown_in_lumen(client)
        assert [
            start.astimezone(ZoneInfo("Europe/Warsaw")).hour
            for start, _, title in shown
            if title == "Grammar"
        ] == [12, 12, 15, 15, 15]

    # GIVEN a series in the calendar with one lesson moved by hand
    # WHEN the tutor deletes the series with its upcoming lessons and the outbox is processed
    # THEN only the event of the standalone lesson is left
    async def test_removes_a_deleted_series_with_its_exceptions(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        await move_one_lesson(client, synced_series)
        await relay()
        await client.delete(f"/api/v1/lessons/series/{synced_series['id']}?lessons=delete")

        await relay()

        assert set(google_calendar.events) == {event_id(lesson)}

    # GIVEN a series in the calendar with a lesson completed ahead and one cancelled with payment
    # WHEN the tutor deletes the series with its upcoming lessons and the outbox is processed
    # THEN the completed lesson has its own event before and after, and the cancelled one has none
    async def test_keeps_the_event_of_a_charged_lesson(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        [completed, cancelled, _] = await upcoming_lessons(client, synced_series)
        for changed, status in (
            (completed, {"status": "COMPLETED"}),
            (cancelled, {"status": "CANCELLED", "chargeable": True}),
        ):
            await client.patch(f"/api/v1/lessons/{changed['id']}/status", json=status)
        await relay()
        before = set(google_calendar.events)
        await client.delete(f"/api/v1/lessons/series/{synced_series['id']}?lessons=delete")

        await relay()

        assert before == {event_id(synced_series), event_id(completed), event_id(lesson)}
        assert set(google_calendar.events) == {event_id(completed), event_id(lesson)}
        assert await open_messages() == 0

    # GIVEN a series in the calendar
    # WHEN the tutor deletes the series but keeps its lessons, and the outbox is processed
    # THEN the recurring event is gone, and each upcoming lesson has its own event
    async def test_gives_the_kept_lessons_their_own_events(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        upcoming = await upcoming_lessons(client, synced_series)
        await client.delete(f"/api/v1/lessons/series/{synced_series['id']}?lessons=keep")

        await relay()

        assert set(google_calendar.events) == {event_id(item) for item in [lesson, *upcoming]}


class TestDeletedCalendar:
    # GIVEN a calendar that the tutor deleted in Google
    # WHEN a lesson is changed and the outbox is processed
    # THEN a new calendar is active and has the lesson
    async def test_moves_the_lessons_into_a_new_calendar(
        self, relay, google_calendar, synced, client, lesson
    ):
        google_calendar.delete_calendar()
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Present perfect"})

        await relay()

        assert len(google_calendar.created_calendars) == 2
        assert await scalar("SELECT calendar_id FROM calendar_sync WHERE active") == NEW_CALENDAR_ID
        assert google_calendar.events[event_id(lesson)]["summary"] == "Present perfect"
        assert await open_messages() == 0

    # GIVEN a calendar with a series that the tutor deleted in Google
    # WHEN the series is changed and the outbox is processed
    # THEN the new calendar has one event for the series, with the new title
    async def test_moves_a_series_into_a_new_calendar(
        self, relay, google_calendar, synced_series, client, lesson
    ):
        google_calendar.delete_calendar()
        await client.patch(
            f"/api/v1/lessons/series/{synced_series['id']}", json={"title": "Reading"}
        )

        await relay()

        assert google_calendar.calendar_id == NEW_CALENDAR_ID
        assert set(google_calendar.events) == {event_id(synced_series), event_id(lesson)}
        assert google_calendar.events[event_id(synced_series)]["summary"] == "Reading"


class TestRevokedAccess:
    # GIVEN a tutor who took back the access to the calendar
    # WHEN the change of permissions is processed
    # THEN the sync is paused, and Google is not called
    async def test_pauses_the_sync_without_calling_google(
        self, relay, google_calendar, synced, permissions_changed
    ):
        sent = len(google_calendar.requests)
        await grant_scope(SIGN_IN_SCOPE)
        await permissions_changed()

        await relay()

        assert len(google_calendar.requests) == sent
        assert await scalar("SELECT active FROM calendar_sync") is False

    # GIVEN an access to the calendar that is lost without a message about it
    # WHEN a lesson is changed and the outbox is processed
    # THEN the sync is paused, and Google is not called
    async def test_pauses_on_the_next_lesson_change_too(
        self, relay, google_calendar, synced, client, lesson
    ):
        sent = len(google_calendar.requests)
        await grant_scope(SIGN_IN_SCOPE)
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Present perfect"})

        await relay()

        assert len(google_calendar.requests) == sent
        assert await scalar("SELECT active FROM calendar_sync") is False

    # GIVEN a paused sync and a lesson changed during the pause
    # WHEN the tutor gives the access again
    # THEN the same calendar is used, and its event has the new title
    async def test_resumes_into_the_same_calendar(
        self, relay, google_calendar, synced, client, lesson, permissions_changed
    ):
        await grant_scope(SIGN_IN_SCOPE)
        await permissions_changed()
        await relay()
        await client.patch(f"/api/v1/lessons/{lesson['id']}", json={"title": "Present perfect"})

        await grant_scope(CALENDAR_SCOPE)
        await permissions_changed()
        await relay()

        assert len(google_calendar.created_calendars) == 1
        assert await scalar("SELECT active FROM calendar_sync") is True
        assert google_calendar.events[event_id(lesson)]["summary"] == "Present perfect"


class TestReplacedGoogleAccount:
    # GIVEN an upcoming lesson in the calendar of the Google account connected first
    # WHEN a sign-in replaces that account and the tutor enables the calendar for the new one
    # THEN the lesson is in a calendar of the new account without being edited
    async def test_enabling_the_calendar_again_fills_the_calendar_of_the_new_account(
        self, relay, google_calendar, synced, client, lesson, new_google_account
    ):
        new_google_account(SIGN_IN_SCOPE)
        await client.get("/api/v1/auth/callback/google")
        await relay()

        new_google_account(CALENDAR_SCOPE)
        await client.get("/api/v1/integrations/GOOGLE/connect?permission=CALENDAR")
        await client.get("/api/v1/integrations/GOOGLE/callback")
        await relay()

        assert google_calendar.account == "Bearer ya29.new-account"
        assert google_calendar.events[event_id(lesson)]["summary"] == "Past simple"
