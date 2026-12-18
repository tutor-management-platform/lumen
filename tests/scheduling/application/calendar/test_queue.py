from unittest.mock import AsyncMock

import pytest

from lumen.core.outbox import Outbox
from lumen.scheduling.application.calendar import LessonCalendarQueue, SyncLessonCalendar
from lumen.scheduling.domain.interfaces.repositories import CalendarSyncRepository

CALENDAR_ID = "lumen@group.calendar.google.com"


@pytest.fixture
def calendar_sync_repo() -> AsyncMock:
    repo = AsyncMock(spec=CalendarSyncRepository)
    repo.get_active_calendar.return_value = CALENDAR_ID
    return repo


@pytest.fixture
def outbox() -> AsyncMock:
    return AsyncMock(spec=Outbox)


@pytest.fixture
def queue(calendar_sync_repo, outbox) -> LessonCalendarQueue:
    return LessonCalendarQueue(calendar_sync_repo, outbox)


class TestEnqueue:
    async def test_queues_a_lesson_of_a_synced_tutor(self, queue, outbox, tutor_id, lesson):
        await queue.enqueue(tutor_id, lesson.id)

        outbox.enqueue.assert_awaited_once_with(lesson.id, SyncLessonCalendar(tutor_id=tutor_id))

    async def test_skips_a_tutor_without_an_active_calendar(
        self, queue, calendar_sync_repo, outbox, tutor_id, lesson
    ):
        calendar_sync_repo.get_active_calendar.return_value = None

        await queue.enqueue(tutor_id, lesson.id)

        outbox.enqueue.assert_not_awaited()
