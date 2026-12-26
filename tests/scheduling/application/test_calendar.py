from datetime import timedelta
from unittest.mock import AsyncMock, call
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.core.outbox import Outbox
from lumen.identity.domain.user import Role, User
from lumen.scheduling.application.calendar import (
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
from lumen.scheduling.domain.ports import CalendarSyncRepository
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
    def user(self, tutor_id) -> User:
        return User(
            id=tutor_id,
            email="ada@lumen.io",
            password_hash="hashed",
            full_name="Ada Lovelace",
            role=Role.TUTOR,
            timezone=ZoneInfo("Europe/Lisbon"),
        )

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
    def get_user(self, user) -> AsyncMock:
        return AsyncMock(return_value=user)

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


def sent_event(calendar_provider: AsyncMock) -> CalendarEvent:
    event: CalendarEvent = calendar_provider.insert_event.await_args.args[2]
    return event


class TestSyncLessonCalendar:
    @pytest.fixture
    def calendar_sync_repo(self) -> AsyncMock:
        repo = AsyncMock(spec=CalendarSyncRepository)
        repo.get_active_calendar.return_value = CALENDAR_ID
        repo.get_event_calendar.return_value = None
        return repo

    @pytest.fixture
    def get_access_token(self) -> AsyncMock:
        return AsyncMock(return_value=ACCESS_TOKEN)

    @pytest.fixture
    def calendar_provider(self) -> AsyncMock:
        return AsyncMock(spec=CalendarProvider)

    @pytest.fixture
    def outbox(self) -> AsyncMock:
        return AsyncMock(spec=Outbox)

    @pytest.fixture
    def use_case(
        self,
        uow,
        calendar_sync_repo,
        lesson_repo,
        outbox,
        get_workspace,
        get_access_token,
        calendar_provider,
    ) -> SyncLessonCalendarUseCase:
        return SyncLessonCalendarUseCase(
            uow,
            calendar_sync_repo,
            lesson_repo,
            outbox,
            get_workspace,
            get_access_token,
            calendar_provider,
        )

    @pytest.fixture
    def sync(self, use_case, tutor_id, lesson):
        async def run() -> None:
            await use_case(tutor_id, lesson.id)

        return run

    class TestNewEvent:
        # GIVEN a lesson with a title, a description and a link
        # WHEN the lesson is synced for the first time
        # THEN an event with the same details, start and end is inserted under the id of the lesson
        async def test_inserts_the_lesson_as_an_event(
            self, use_case, calendar_provider, make_lesson, lesson_repo, tutor_id
        ):
            lesson = make_lesson(
                title="Past simple",
                description="Bring the workbook",
                meeting_url="https://meet.google.com/abc-mnop-xyz",
            )
            lesson_repo.get_by_id.return_value = lesson

            await use_case(tutor_id, lesson.id)

            calendar_provider.insert_event.assert_awaited_once_with(
                ACCESS_TOKEN,
                CALENDAR_ID,
                CalendarEvent(
                    id=lesson.id.hex,
                    summary="Past simple",
                    description="Bring the workbook",
                    location="https://meet.google.com/abc-mnop-xyz",
                    start=lesson.scheduled_start,
                    end=lesson.scheduled_start + timedelta(minutes=60),
                ),
            )

        # GIVEN a lesson that is not in the calendar yet
        # WHEN the lesson is synced
        # THEN the calendar of its event is stored and saved
        async def test_remembers_the_calendar_of_the_event(
            self, sync, calendar_sync_repo, lesson, uow
        ):
            await sync()

            calendar_sync_repo.save_event.assert_awaited_once_with(lesson.id, CALENDAR_ID)
            uow.commit.assert_awaited_once()

        # GIVEN a lesson whose event is in an old calendar
        # WHEN the lesson is synced
        # THEN the event is inserted into the active calendar and not updated in the old one
        async def test_inserts_again_into_a_new_calendar(
            self, sync, calendar_sync_repo, calendar_provider
        ):
            calendar_sync_repo.get_event_calendar.return_value = OLD_CALENDAR_ID

            await sync()

            calendar_provider.insert_event.assert_awaited_once()
            calendar_provider.update_event.assert_not_awaited()

    class TestKnownEvent:
        # GIVEN a lesson whose event is in the active calendar
        # WHEN the lesson is synced
        # THEN the event is updated and not inserted again
        async def test_updates_the_event(self, sync, calendar_sync_repo, calendar_provider, lesson):
            calendar_sync_repo.get_event_calendar.return_value = CALENDAR_ID

            await sync()

            calendar_provider.insert_event.assert_not_awaited()
            event = calendar_provider.update_event.await_args.args[2]
            assert event.id == lesson.id.hex
            calendar_sync_repo.save_event.assert_not_awaited()

    class TestMissingCalendar:
        # GIVEN a calendar that the tutor deleted in Google
        # WHEN a new or a known event is synced to it
        # THEN the calendar is forgotten, and the set-up of a new one is queued
        @pytest.mark.parametrize(
            ("event_calendar", "failing"), [(None, "insert_event"), (CALENDAR_ID, "update_event")]
        )
        async def test_forgets_the_calendar_and_sets_up_a_new_one(
            self,
            sync,
            calendar_sync_repo,
            calendar_provider,
            outbox,
            tutor_id,
            uow,
            event_calendar,
            failing,
        ):
            calendar_sync_repo.get_event_calendar.return_value = event_calendar
            getattr(calendar_provider, failing).side_effect = CalendarNotFoundError(
                "Not Found", 404
            )

            await sync()

            calendar_sync_repo.delete_calendar.assert_awaited_once_with(tutor_id, CALENDAR_ID)
            outbox.enqueue.assert_awaited_once_with(tutor_id, SetUpCalendar())
            calendar_sync_repo.save_event.assert_not_awaited()
            uow.commit.assert_awaited_once()

    class TestSummary:
        # GIVEN a lesson of a class without a title
        # WHEN the lesson is synced
        # THEN the event has the name of the class
        async def test_falls_back_to_the_workspace_name(
            self, sync, calendar_provider, make_lesson, lesson_repo, workspace
        ):
            lesson_repo.get_by_id.return_value = make_lesson(workspace_id=workspace.id)

            await sync()

            assert sent_event(calendar_provider).summary == "Math"

        # GIVEN a lesson without a title and a class
        # WHEN the lesson is synced
        # THEN the event has the general name "Lesson"
        async def test_falls_back_to_a_generic_name(self, sync, calendar_provider):
            await sync()

            assert sent_event(calendar_provider).summary == "Lesson"

    class TestRemoval:
        # GIVEN a lesson that is deleted or cancelled
        # WHEN the lesson is synced
        # THEN its event is removed from the calendar and forgotten
        @pytest.mark.parametrize("gone", ["deleted", "cancelled"])
        async def test_deletes_the_event_of_a_lesson_that_will_not_happen(
            self, sync, lesson_repo, calendar_provider, calendar_sync_repo, lesson, gone
        ):
            if gone == "deleted":
                lesson_repo.get_by_id.return_value = None
            else:
                lesson.change_status(LessonStatus.CANCELLED)

            await sync()

            calendar_provider.delete_event.assert_awaited_once_with(
                ACCESS_TOKEN, CALENDAR_ID, lesson.id.hex
            )
            calendar_sync_repo.delete_event.assert_awaited_once_with(lesson.id)
            calendar_provider.insert_event.assert_not_awaited()

    class TestNoAccess:
        # GIVEN a tutor without an active calendar
        # WHEN a lesson is synced
        # THEN Google is not called, and no access token is requested
        async def test_skips_a_tutor_without_an_active_calendar(
            self, sync, calendar_sync_repo, get_access_token, calendar_provider, uow
        ):
            calendar_sync_repo.get_active_calendar.return_value = None

            await sync()

            get_access_token.assert_not_awaited()
            calendar_provider.insert_event.assert_not_awaited()
            uow.commit.assert_awaited_once()

        # GIVEN a tutor who took back the access to the calendar
        # WHEN a lesson is synced
        # THEN the sync is paused, and no event is inserted
        async def test_pauses_a_tutor_who_revoked_access(
            self, sync, get_access_token, calendar_sync_repo, calendar_provider, tutor_id, uow
        ):
            get_access_token.return_value = None

            await sync()

            calendar_sync_repo.pause.assert_awaited_once_with(tutor_id)
            calendar_provider.insert_event.assert_not_awaited()
            uow.commit.assert_awaited_once()
