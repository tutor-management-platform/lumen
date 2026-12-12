from datetime import timedelta
from unittest.mock import AsyncMock

import pytest

from lumen.core.outbox import Outbox
from lumen.scheduling.application.calendar import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
    SetUpCalendar,
)
from lumen.scheduling.application.usecases import SyncLessonCalendarUseCase
from lumen.scheduling.domain.entities import LessonStatus
from lumen.scheduling.domain.interfaces.repositories import CalendarSyncRepository

ACCESS_TOKEN = "ya29.access"
CALENDAR_ID = "lumen@group.calendar.google.com"
OLD_CALENDAR_ID = "old@group.calendar.google.com"


@pytest.fixture
def calendar_sync_repo() -> AsyncMock:
    repo = AsyncMock(spec=CalendarSyncRepository)
    repo.get_active_calendar.return_value = CALENDAR_ID
    repo.get_event_calendar.return_value = None
    return repo


@pytest.fixture
def get_access_token() -> AsyncMock:
    return AsyncMock(return_value=ACCESS_TOKEN)


@pytest.fixture
def calendar_provider() -> AsyncMock:
    return AsyncMock(spec=CalendarProvider)


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def use_case(
    uow, calendar_sync_repo, lesson_repo, outbox, get_workspace, get_access_token, calendar_provider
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
def sync(use_case, tutor_id, lesson):
    async def run() -> None:
        await use_case(tutor_id, lesson.id)

    return run


def sent_event(calendar_provider: AsyncMock) -> CalendarEvent:
    event: CalendarEvent = calendar_provider.insert_event.await_args.args[2]
    return event


class TestNewEvent:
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

    async def test_remembers_the_calendar_of_the_event(self, sync, calendar_sync_repo, lesson, uow):
        await sync()

        calendar_sync_repo.save_event.assert_awaited_once_with(lesson.id, CALENDAR_ID)
        uow.commit.assert_awaited_once()

    async def test_inserts_again_into_a_new_calendar(
        self, sync, calendar_sync_repo, calendar_provider
    ):
        calendar_sync_repo.get_event_calendar.return_value = OLD_CALENDAR_ID

        await sync()

        calendar_provider.insert_event.assert_awaited_once()
        calendar_provider.update_event.assert_not_awaited()


class TestKnownEvent:
    async def test_updates_the_event(self, sync, calendar_sync_repo, calendar_provider, lesson):
        calendar_sync_repo.get_event_calendar.return_value = CALENDAR_ID

        await sync()

        calendar_provider.insert_event.assert_not_awaited()
        event = calendar_provider.update_event.await_args.args[2]
        assert event.id == lesson.id.hex
        calendar_sync_repo.save_event.assert_not_awaited()


class TestMissingCalendar:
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
        getattr(calendar_provider, failing).side_effect = CalendarNotFoundError("Not Found", 404)

        await sync()

        calendar_sync_repo.delete_calendar.assert_awaited_once_with(tutor_id, CALENDAR_ID)
        outbox.enqueue.assert_awaited_once_with(tutor_id, SetUpCalendar())
        calendar_sync_repo.save_event.assert_not_awaited()
        uow.commit.assert_awaited_once()


class TestSummary:
    async def test_falls_back_to_the_workspace_name(
        self, sync, calendar_provider, make_lesson, lesson_repo, workspace
    ):
        lesson_repo.get_by_id.return_value = make_lesson(workspace_id=workspace.id)

        await sync()

        assert sent_event(calendar_provider).summary == "Math"

    async def test_falls_back_to_a_generic_name(self, sync, calendar_provider):
        await sync()

        assert sent_event(calendar_provider).summary == "Lesson"


class TestRemoval:
    async def test_deletes_the_event_of_a_deleted_lesson(
        self, sync, lesson_repo, calendar_provider, calendar_sync_repo, lesson
    ):
        lesson_repo.get_by_id.return_value = None

        await sync()

        calendar_provider.delete_event.assert_awaited_once_with(
            ACCESS_TOKEN, CALENDAR_ID, lesson.id.hex
        )
        calendar_sync_repo.delete_event.assert_awaited_once_with(lesson.id)

    async def test_deletes_the_event_of_a_cancelled_lesson(
        self, sync, calendar_provider, calendar_sync_repo, lesson
    ):
        lesson.change_status(LessonStatus.CANCELLED)

        await sync()

        calendar_provider.delete_event.assert_awaited_once_with(
            ACCESS_TOKEN, CALENDAR_ID, lesson.id.hex
        )
        calendar_sync_repo.delete_event.assert_awaited_once_with(lesson.id)
        calendar_provider.insert_event.assert_not_awaited()


class TestNoAccess:
    async def test_skips_a_tutor_without_an_active_calendar(
        self, sync, calendar_sync_repo, get_access_token, calendar_provider, uow
    ):
        calendar_sync_repo.get_active_calendar.return_value = None

        await sync()

        get_access_token.assert_not_awaited()
        calendar_provider.insert_event.assert_not_awaited()
        uow.commit.assert_awaited_once()

    async def test_pauses_a_tutor_who_revoked_access(
        self, sync, get_access_token, calendar_sync_repo, calendar_provider, tutor_id, uow
    ):
        get_access_token.return_value = None

        await sync()

        calendar_sync_repo.pause.assert_awaited_once_with(tutor_id)
        calendar_provider.insert_event.assert_not_awaited()
        uow.commit.assert_awaited_once()
