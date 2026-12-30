from datetime import UTC, date, datetime, time, timedelta
from unittest.mock import AsyncMock, call
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from dateutil.rrule import rrulestr

from lumen.core.outbox import Outbox
from lumen.scheduling.application.calendar import (
    CalendarEventSender,
    LessonCalendarQueue,
    SetUpCalendar,
    SetUpCalendarUseCase,
    SyncLessonCalendar,
    SyncLessonCalendarUseCase,
    SyncSeriesCalendar,
    SyncSeriesCalendarUseCase,
)
from lumen.scheduling.application.ports import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
)
from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.domain.ports import CalendarEventRepository, CalendarSyncRepository
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonSeries, LessonTemplate
from lumen.shared.domain.ids import LessonId, LessonSeriesId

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
    # WHEN a lesson without a series is put in the queue
    # THEN only a message to sync the lesson is in the outbox
    async def test_queues_a_lesson_of_a_synced_tutor(self, queue, outbox, tutor_id, lesson):
        await queue.enqueue_lesson(lesson)

        outbox.enqueue.assert_awaited_once_with(lesson.id, SyncLessonCalendar(tutor_id=tutor_id))

    # GIVEN a lesson that follows a series or is an exception of it
    # WHEN the lesson is put in the queue
    # THEN both the lesson and its series are queued
    @pytest.mark.parametrize("is_series_exception", [False, True])
    async def test_queues_a_lesson_together_with_its_series(
        self, queue, outbox, tutor_id, make_lesson, is_series_exception
    ):
        series_id = LessonSeriesId(uuid4())
        lesson = make_lesson(series_id=series_id, is_series_exception=is_series_exception)

        await queue.enqueue_lesson(lesson)

        assert outbox.enqueue.await_args_list == [
            call(lesson.id, SyncLessonCalendar(tutor_id=tutor_id)),
            call(series_id, SyncSeriesCalendar(tutor_id=tutor_id)),
        ]

    # GIVEN two lessons and two series
    # WHEN they are put in the queue together
    # THEN each has a message, lessons first, and the calendar is checked once
    async def test_queues_lessons_before_series(self, queue, calendar_sync_repo, outbox, tutor_id):
        lesson_ids = [LessonId(uuid4()), LessonId(uuid4())]
        series_ids = [LessonSeriesId(uuid4()), LessonSeriesId(uuid4())]

        await queue.enqueue(tutor_id, lesson_ids, series_ids)

        assert outbox.enqueue.await_args_list == [
            *[call(lesson_id, SyncLessonCalendar(tutor_id=tutor_id)) for lesson_id in lesson_ids],
            *[call(series_id, SyncSeriesCalendar(tutor_id=tutor_id)) for series_id in series_ids],
        ]
        calendar_sync_repo.get_active_calendar.assert_awaited_once_with(tutor_id)

    # GIVEN a tutor without an active calendar
    # WHEN a lesson and a series of this tutor are put in the queue
    # THEN the outbox stays empty
    async def test_skips_a_tutor_without_an_active_calendar(
        self, queue, calendar_sync_repo, outbox, tutor_id, lesson
    ):
        calendar_sync_repo.get_active_calendar.return_value = None

        await queue.enqueue(tutor_id, [lesson.id], [LessonSeriesId(uuid4())])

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
    def upcoming_series(self) -> list[LessonSeriesId]:
        return [LessonSeriesId(uuid4())]

    @pytest.fixture
    def series_repo(self, series_repo, upcoming_series) -> AsyncMock:
        series_repo.list_upcoming_ids.return_value = upcoming_series
        return series_repo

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
        series_repo,
        outbox,
        get_access_token,
        get_user,
        calendar_provider,
    ) -> SetUpCalendarUseCase:
        return SetUpCalendarUseCase(
            uow,
            calendar_sync_repo,
            lesson_repo,
            series_repo,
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

        # GIVEN a tutor with two upcoming lessons and an upcoming series
        # WHEN the calendar is set up
        # THEN both lessons and the series are queued for the calendar
        async def test_queues_the_upcoming_lessons_and_series(
            self, use_case, lesson_repo, series_repo, outbox, upcoming, upcoming_series, tutor_id
        ):
            await use_case(tutor_id)

            assert outbox.enqueue.await_args_list == [
                *[call(lesson_id, SyncLessonCalendar(tutor_id=tutor_id)) for lesson_id in upcoming],
                *[
                    call(series_id, SyncSeriesCalendar(tutor_id=tutor_id))
                    for series_id in upcoming_series
                ],
            ]
            lesson_repo.list_upcoming_ids.assert_awaited_once_with(tutor_id)
            series_repo.list_upcoming_ids.assert_awaited_once_with(tutor_id)

    class TestKnownCalendar:
        # GIVEN a tutor whose calendar is known but paused
        # WHEN the calendar is set up
        # THEN the same calendar is activated without a new one, and the events are queued
        async def test_resumes_a_paused_calendar(
            self, use_case, calendar_sync_repo, calendar_provider, outbox, tutor_id
        ):
            calendar_sync_repo.get_calendar.return_value = CALENDAR_ID

            await use_case(tutor_id)

            calendar_provider.create_calendar.assert_not_awaited()
            calendar_sync_repo.activate.assert_awaited_once_with(tutor_id, CALENDAR_ID)
            assert outbox.enqueue.await_count == 3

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

    # GIVEN a lesson of a series that was changed by hand
    # WHEN the lesson is synced
    # THEN it has an event of its own
    async def test_sends_an_exception_of_a_series(self, sync, send_event, make_lesson, lesson_repo):
        exception = make_lesson(series_id=LessonSeriesId(uuid4()), is_series_exception=True)
        lesson_repo.get_by_id.return_value = exception

        await sync()

        assert sent_event(send_event).id == exception.id.hex

    # GIVEN a lesson that is deleted, cancelled or follows a series
    # WHEN the lesson is synced
    # THEN it has no event of its own
    @pytest.mark.parametrize("state", ["deleted", "cancelled", "follows-series"])
    async def test_sends_no_event(
        self, sync, lesson_repo, send_event, make_lesson, tutor_id, lesson, uow, state
    ):
        lesson_repo.get_by_id.return_value = {
            "deleted": None,
            "cancelled": make_lesson(status=LessonStatus.CANCELLED),
            "follows-series": make_lesson(series_id=LessonSeriesId(uuid4())),
        }[state]

        await sync()

        send_event.assert_awaited_once_with(tutor_id, lesson.id, None)
        uow.commit.assert_awaited_once()


def starts_in_google(event: CalendarEvent) -> list[datetime]:
    dtstart = event.start.astimezone(ZoneInfo(event.time_zone))
    return list(rrulestr("\n".join(event.recurrence), dtstart=dtstart, tzids=ZoneInfo))


class TestSyncSeriesCalendar:
    @pytest.fixture
    def series(self, tutor_id, workspace) -> LessonSeries:
        return LessonSeries(
            tutor_id=tutor_id,
            rule=RecurrenceRule.starting(
                weekdays=(Weekday.TU,),
                interval_weeks=1,
                start_time=time(18),
                timezone=ZoneInfo("Europe/Warsaw"),
                first_date=date(2027, 3, 16),
                end=5,
            ),
            template=LessonTemplate(
                workspace_id=workspace.id,
                description="Bring the workbook",
                meeting_url="https://meet.google.com/abc-mnop-xyz",
                duration_minutes=45,
            ),
        )

    @pytest.fixture
    def series_repo(self, series_repo, series) -> AsyncMock:
        series_repo.get_by_id.return_value = series
        return series_repo

    @pytest.fixture
    def lesson_repo(self, lesson_repo, series) -> AsyncMock:
        lesson_repo.list_regular_starts.return_value = series.rule.starts
        return lesson_repo

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, series_repo, get_workspace, send_event
    ) -> SyncSeriesCalendarUseCase:
        return SyncSeriesCalendarUseCase(uow, lesson_repo, series_repo, get_workspace, send_event)

    # GIVEN a series of a class in which every lesson follows the rule
    # WHEN the series is synced
    # THEN one repeating event without excluded dates is sent and saved
    async def test_sends_the_series_as_one_event(self, use_case, send_event, tutor_id, series, uow):
        await use_case(tutor_id, series.id)

        send_event.assert_awaited_once_with(
            tutor_id,
            series.id,
            CalendarEvent(
                id=series.id.hex,
                summary="Math",
                description="Bring the workbook",
                location="https://meet.google.com/abc-mnop-xyz",
                start=datetime(2027, 3, 16, 17, tzinfo=UTC),
                end=datetime(2027, 3, 16, 17, 45, tzinfo=UTC),
                time_zone="Europe/Warsaw",
                recurrence=["RRULE:FREQ=WEEKLY;INTERVAL=1;BYDAY=TU;UNTIL=20270413T215959Z"],
            ),
        )
        uow.commit.assert_awaited_once()

    # GIVEN a series at 18:00 in Warsaw without a lesson before and one after the change of time
    # WHEN the series is synced
    # THEN one line excludes both dates at 18:00 of local time
    async def test_excludes_the_missing_lessons_in_local_time(
        self, use_case, lesson_repo, send_event, tutor_id, series
    ):
        first, _, third, _, fifth = series.rule.starts
        lesson_repo.list_regular_starts.return_value = [first, third, fifth]

        await use_case(tutor_id, series.id)

        assert sent_event(send_event).recurrence == [
            f"RRULE:{series.rule.rrule}",
            "EXDATE;TZID=Europe/Warsaw:20270323T180000,20270406T180000",
        ]

    # GIVEN a series without its first lesson
    # WHEN the series is synced
    # THEN the event starts at the second lesson, and the first date is not excluded
    async def test_starts_at_the_first_lesson_left(
        self, use_case, lesson_repo, send_event, tutor_id, series
    ):
        lesson_starts = series.rule.starts[1:]
        lesson_repo.list_regular_starts.return_value = lesson_starts

        await use_case(tutor_id, series.id)

        event = sent_event(send_event)
        assert (event.start, event.end) == (
            lesson_starts[0],
            lesson_starts[0] + timedelta(minutes=45),
        )
        assert event.recurrence == [f"RRULE:{series.rule.rrule}"]

    # GIVEN a series on Monday and Wednesday, every week or every second one, without some lessons
    # WHEN the event is read by another parser of repeating events
    # THEN it has exactly the lessons of the series, also after the change to summer time
    @pytest.mark.parametrize("interval_weeks", [1, 2])
    @pytest.mark.parametrize(
        "missing",
        [set(), {0}, {0, 1}, {2, 3}, {0, 3, 7}],
        ids=["none", "first", "first-two", "middle", "first-middle-last"],
    )
    async def test_repeats_exactly_at_the_lessons(
        self, use_case, lesson_repo, send_event, tutor_id, series, interval_weeks, missing
    ):
        series.rule = RecurrenceRule.starting(
            weekdays=(Weekday.MO, Weekday.WE),
            interval_weeks=interval_weeks,
            start_time=time(18),
            timezone=ZoneInfo("Europe/Warsaw"),
            first_date=date(2027, 3, 10),
            end=8,
        )
        lesson_starts = [
            start for index, start in enumerate(series.rule.starts) if index not in missing
        ]
        lesson_repo.list_regular_starts.return_value = lesson_starts

        await use_case(tutor_id, series.id)

        assert starts_in_google(sent_event(send_event)) == lesson_starts

    # GIVEN a series that is deleted, or has no lessons left that follow it
    # WHEN the series is synced
    # THEN it has no event
    @pytest.mark.parametrize("state", ["deleted", "no-lessons"])
    async def test_sends_no_event(
        self, use_case, lesson_repo, series_repo, send_event, tutor_id, series, uow, state
    ):
        if state == "deleted":
            series_repo.get_by_id.return_value = None
        else:
            lesson_repo.list_regular_starts.return_value = []

        await use_case(tutor_id, series.id)

        send_event.assert_awaited_once_with(tutor_id, series.id, None)
        uow.commit.assert_awaited_once()
