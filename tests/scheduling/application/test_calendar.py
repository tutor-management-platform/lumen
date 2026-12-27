from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, call
from uuid import uuid4

import pytest

from lumen.core.outbox import Outbox
from lumen.scheduling.application.calendar import (
    CalendarEventSender,
    LessonCalendarQueue,
    SetUpCalendar,
    SetUpCalendarUseCase,
    SyncLessonCalendar,
    SyncLessonCalendarUseCase,
)
from lumen.scheduling.application.ports import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
)
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.domain.ports import CalendarEventRepository, CalendarSyncRepository
from lumen.shared.domain.ids import LessonId

ACCESS_TOKEN = "ya29.access"
CALENDAR_ID = "lumen@group.calendar.google.com"
NEW_CALENDAR_ID = "fresh@group.calendar.google.com"
OLD_CALENDAR_ID = "old@group.calendar.google.com"


class TestEnqueue:
    @pytest.fixture
    def calendar_sync_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=CalendarSyncRepository)
        repo.get_active_calendar.return_value = CALENDAR_ID
        return repo

    @pytest.fixture
    def outbox(self) -> AsyncMock:
        return AsyncMock(spec=Outbox)

    @pytest.fixture
    def queue(self, calendar_sync_repo, outbox) -> LessonCalendarQueue:
        return LessonCalendarQueue(calendar_sync_repo, outbox)

    # GIVEN a tutor with an active calendar
    # WHEN a lesson of this tutor is put in the queue
    # THEN a message to sync the lesson is in the outbox
    async def test_queues_a_lesson_of_a_synced_tutor(self, queue, outbox, tutor_id, lesson):
        await queue.enqueue(tutor_id, lesson.id)

        outbox.enqueue.assert_awaited_once_with(lesson.id, SyncLessonCalendar(tutor_id=tutor_id))

    # GIVEN a tutor without an active calendar
    # WHEN a lesson of this tutor is put in the queue
    # THEN the outbox stays empty
    async def test_skips_a_tutor_without_an_active_calendar(
        self, queue, calendar_sync_repo, outbox, tutor_id, lesson
    ):
        calendar_sync_repo.get_active_calendar.return_value = None

        await queue.enqueue(tutor_id, lesson.id)

        outbox.enqueue.assert_not_awaited()


class TestSetUpCalendar:
    @pytest.fixture
    def upcoming(self) -> list[LessonId]:
        return [LessonId(uuid4()), LessonId(uuid4())]

    @pytest.fixture
    def lesson_repo(self, lesson_repo, upcoming) -> AsyncMock:
        lesson_repo.list_upcoming_ids.return_value = upcoming
        return lesson_repo

    @pytest.fixture
    def calendar_sync_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=CalendarSyncRepository)
        repo.get_active_calendar.return_value = None
        repo.get_calendar.return_value = None
        return repo

    @pytest.fixture
    def outbox(self) -> AsyncMock:
        return AsyncMock(spec=Outbox)

    @pytest.fixture
    def get_access_token(self) -> AsyncMock:
        return AsyncMock(return_value=ACCESS_TOKEN)

    @pytest.fixture
    def calendar_provider(self) -> AsyncMock:
        provider = AsyncMock(spec=CalendarProvider)
        provider.create_calendar.return_value = NEW_CALENDAR_ID
        return provider

    @pytest.fixture
    def use_case(
        self,
        uow,
        calendar_sync_repo,
        lesson_repo,
        outbox,
        get_access_token,
        get_user,
        calendar_provider,
    ) -> SetUpCalendarUseCase:
        return SetUpCalendarUseCase(
            uow,
            calendar_sync_repo,
            lesson_repo,
            outbox,
            get_access_token,
            get_user,
            calendar_provider,
        )

    class TestNewCalendar:
        # GIVEN a tutor in Lisbon without a calendar
        # WHEN the calendar is set up
        # THEN a calendar named Lumen is created in the time zone of the tutor
        async def test_creates_a_lumen_calendar_in_the_tutors_time_zone(
            self, use_case, calendar_provider, tutor_id
        ):
            await use_case(tutor_id)

            calendar_provider.create_calendar.assert_awaited_once_with(
                ACCESS_TOKEN, "Lumen", "Europe/Lisbon"
            )

        # GIVEN a tutor without a calendar
        # WHEN the calendar is set up
        # THEN the sync is activated with the new calendar and saved
        async def test_activates_the_sync(self, use_case, calendar_sync_repo, uow, tutor_id):
            await use_case(tutor_id)

            calendar_sync_repo.activate.assert_awaited_once_with(tutor_id, NEW_CALENDAR_ID)
            uow.commit.assert_awaited_once()

        # GIVEN a tutor with two upcoming lessons
        # WHEN the calendar is set up
        # THEN both lessons are queued for the calendar
        async def test_queues_the_upcoming_lessons(self, use_case, outbox, upcoming, tutor_id):
            await use_case(tutor_id)

            event = SyncLessonCalendar(tutor_id=tutor_id)
            assert outbox.enqueue.await_args_list == [
                call(lesson_id, event) for lesson_id in upcoming
            ]

    class TestKnownCalendar:
        # GIVEN a tutor whose calendar is known but paused
        # WHEN the calendar is set up
        # THEN the same calendar is activated without a new one, and the lessons are queued
        async def test_resumes_a_paused_calendar(
            self, use_case, calendar_sync_repo, calendar_provider, outbox, tutor_id
        ):
            calendar_sync_repo.get_calendar.return_value = CALENDAR_ID

            await use_case(tutor_id)

            calendar_provider.create_calendar.assert_not_awaited()
            calendar_sync_repo.activate.assert_awaited_once_with(tutor_id, CALENDAR_ID)
            assert outbox.enqueue.await_count == 2

        # GIVEN a tutor with an active calendar
        # WHEN the calendar is set up again
        # THEN nothing is created, activated or queued
        async def test_leaves_an_active_calendar_alone(
            self, use_case, calendar_sync_repo, calendar_provider, outbox, tutor_id
        ):
            calendar_sync_repo.get_active_calendar.return_value = CALENDAR_ID

            await use_case(tutor_id)

            calendar_provider.create_calendar.assert_not_awaited()
            calendar_sync_repo.activate.assert_not_awaited()
            outbox.enqueue.assert_not_awaited()

    class TestNoAccess:
        # GIVEN a tutor who gave no access to the calendar
        # WHEN the calendar is set up
        # THEN the sync is paused, and no calendar is created
        async def test_pauses_the_sync(
            self, use_case, get_access_token, calendar_sync_repo, calendar_provider, uow, tutor_id
        ):
            get_access_token.return_value = None

            await use_case(tutor_id)

            calendar_sync_repo.pause.assert_awaited_once_with(tutor_id)
            calendar_provider.create_calendar.assert_not_awaited()
            uow.commit.assert_awaited_once()


class TestCalendarEventSender:
    @pytest.fixture
    def owner_id(self) -> LessonId:
        return LessonId(uuid4())

    @pytest.fixture
    def event(self, owner_id) -> CalendarEvent:
        return CalendarEvent(
            id=owner_id.hex,
            summary="Past simple",
            description=None,
            location=None,
            start=datetime(2026, 9, 1, 17, tzinfo=UTC),
            end=datetime(2026, 9, 1, 18, tzinfo=UTC),
        )

    @pytest.fixture
    def calendar_sync_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=CalendarSyncRepository)
        repo.get_active_calendar.return_value = CALENDAR_ID
        return repo

    @pytest.fixture
    def event_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=CalendarEventRepository)
        repo.get_calendar.return_value = None
        return repo

    @pytest.fixture
    def outbox(self) -> AsyncMock:
        return AsyncMock(spec=Outbox)

    @pytest.fixture
    def get_access_token(self) -> AsyncMock:
        return AsyncMock(return_value=ACCESS_TOKEN)

    @pytest.fixture
    def calendar_provider(self) -> AsyncMock:
        return AsyncMock(spec=CalendarProvider)

    @pytest.fixture
    def send_event(
        self, calendar_sync_repo, event_repo, outbox, get_access_token, calendar_provider
    ) -> CalendarEventSender:
        return CalendarEventSender(
            calendar_sync_repo, event_repo, outbox, get_access_token, calendar_provider
        )

    # GIVEN an event that is in no calendar yet, or in an old one
    # WHEN the event is sent
    # THEN it is inserted into the active calendar, and this calendar is stored for it
    @pytest.mark.parametrize("event_calendar", [None, OLD_CALENDAR_ID])
    async def test_inserts_an_event_that_is_not_in_the_active_calendar(
        self, send_event, event_repo, calendar_provider, tutor_id, owner_id, event, event_calendar
    ):
        event_repo.get_calendar.return_value = event_calendar

        await send_event(tutor_id, owner_id, event)

        calendar_provider.insert_event.assert_awaited_once_with(ACCESS_TOKEN, CALENDAR_ID, event)
        calendar_provider.update_event.assert_not_awaited()
        event_repo.save.assert_awaited_once_with(owner_id, CALENDAR_ID)

    # GIVEN an event that is in the active calendar
    # WHEN the event is sent
    # THEN it is updated and not inserted again
    async def test_updates_a_known_event(
        self, send_event, event_repo, calendar_provider, tutor_id, owner_id, event
    ):
        event_repo.get_calendar.return_value = CALENDAR_ID

        await send_event(tutor_id, owner_id, event)

        calendar_provider.update_event.assert_awaited_once_with(ACCESS_TOKEN, CALENDAR_ID, event)
        calendar_provider.insert_event.assert_not_awaited()
        event_repo.save.assert_not_awaited()

    # GIVEN a lesson or a series that must have no event
    # WHEN nothing is sent for it
    # THEN its event is removed from the calendar and forgotten
    async def test_deletes_the_event(
        self, send_event, event_repo, calendar_provider, tutor_id, owner_id
    ):
        await send_event(tutor_id, owner_id, None)

        calendar_provider.delete_event.assert_awaited_once_with(
            ACCESS_TOKEN, CALENDAR_ID, owner_id.hex
        )
        event_repo.delete.assert_awaited_once_with(owner_id)
        calendar_provider.insert_event.assert_not_awaited()

    # GIVEN a calendar that the tutor deleted in Google
    # WHEN a new or a known event is sent to it
    # THEN the calendar is forgotten, and the set-up of a new one is queued
    @pytest.mark.parametrize(
        ("event_calendar", "failing"), [(None, "insert_event"), (CALENDAR_ID, "update_event")]
    )
    async def test_forgets_a_missing_calendar_and_sets_up_a_new_one(
        self,
        send_event,
        calendar_sync_repo,
        event_repo,
        calendar_provider,
        outbox,
        tutor_id,
        owner_id,
        event,
        event_calendar,
        failing,
    ):
        event_repo.get_calendar.return_value = event_calendar
        getattr(calendar_provider, failing).side_effect = CalendarNotFoundError("Not Found", 404)

        await send_event(tutor_id, owner_id, event)

        calendar_sync_repo.delete_calendar.assert_awaited_once_with(tutor_id, CALENDAR_ID)
        outbox.enqueue.assert_awaited_once_with(tutor_id, SetUpCalendar())
        event_repo.save.assert_not_awaited()

    # GIVEN a tutor without an active calendar
    # WHEN an event is sent
    # THEN Google is not called, and no access token is requested
    async def test_skips_a_tutor_without_an_active_calendar(
        self,
        send_event,
        calendar_sync_repo,
        get_access_token,
        calendar_provider,
        tutor_id,
        owner_id,
        event,
    ):
        calendar_sync_repo.get_active_calendar.return_value = None

        await send_event(tutor_id, owner_id, event)

        get_access_token.assert_not_awaited()
        assert calendar_provider.mock_calls == []

    # GIVEN a tutor who took back the access to the calendar
    # WHEN an event is sent
    # THEN the sync is paused, and Google is not called
    async def test_pauses_a_tutor_who_revoked_access(
        self,
        send_event,
        get_access_token,
        calendar_sync_repo,
        calendar_provider,
        tutor_id,
        owner_id,
        event,
    ):
        get_access_token.return_value = None

        await send_event(tutor_id, owner_id, event)

        calendar_sync_repo.pause.assert_awaited_once_with(tutor_id)
        assert calendar_provider.mock_calls == []


@pytest.fixture
def send_event() -> AsyncMock:
    return AsyncMock()


def sent_event(send_event: AsyncMock) -> CalendarEvent:
    event: CalendarEvent = send_event.await_args.args[2]
    return event


class TestSyncLessonCalendar:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, get_workspace, send_event) -> SyncLessonCalendarUseCase:
        return SyncLessonCalendarUseCase(uow, lesson_repo, get_workspace, send_event)

    @pytest.fixture
    def sync(self, use_case, tutor_id, lesson):
        async def run() -> None:
            await use_case(tutor_id, lesson.id)

        return run

    # GIVEN a lesson with a title, a description and a link
    # WHEN the lesson is synced
    # THEN an event with the same details, start and end is sent and saved
    async def test_sends_the_lesson_as_an_event(
        self, use_case, send_event, make_lesson, lesson_repo, tutor_id, uow
    ):
        lesson = make_lesson(
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.google.com/abc-mnop-xyz",
        )
        lesson_repo.get_by_id.return_value = lesson

        await use_case(tutor_id, lesson.id)

        send_event.assert_awaited_once_with(
            tutor_id,
            lesson.id,
            CalendarEvent(
                id=lesson.id.hex,
                summary="Past simple",
                description="Bring the workbook",
                location="https://meet.google.com/abc-mnop-xyz",
                start=lesson.scheduled_start,
                end=lesson.scheduled_start + timedelta(minutes=60),
            ),
        )
        uow.commit.assert_awaited_once()

    # GIVEN a lesson of a class without a title
    # WHEN the lesson is synced
    # THEN the event has the name of the class
    async def test_falls_back_to_the_workspace_name(
        self, sync, send_event, make_lesson, lesson_repo, workspace
    ):
        lesson_repo.get_by_id.return_value = make_lesson(workspace_id=workspace.id)

        await sync()

        assert sent_event(send_event).summary == "Math"

    # GIVEN a lesson without a title and a class
    # WHEN the lesson is synced
    # THEN the event has the general name "Lesson"
    async def test_falls_back_to_a_generic_name(self, sync, send_event):
        await sync()

        assert sent_event(send_event).summary == "Lesson"

    # GIVEN a lesson that is deleted or cancelled
    # WHEN the lesson is synced
    # THEN it has no event of its own
    @pytest.mark.parametrize("state", ["deleted", "cancelled"])
    async def test_sends_no_event(
        self, sync, lesson_repo, send_event, make_lesson, tutor_id, lesson, uow, state
    ):
        lesson_repo.get_by_id.return_value = {
            "deleted": None,
            "cancelled": make_lesson(status=LessonStatus.CANCELLED),
        }[state]

        await sync()

        send_event.assert_awaited_once_with(tutor_id, lesson.id, None)
        uow.commit.assert_awaited_once()
