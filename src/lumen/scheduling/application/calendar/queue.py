from lumen.core.outbox import Outbox
from lumen.scheduling.application.calendar.commands import SyncLessonCalendar
from lumen.scheduling.domain.interfaces.repositories import CalendarSyncRepository
from lumen.shared.domain.ids import LessonId, UserId


class LessonCalendarQueue:
    def __init__(self, calendar_sync_repo: CalendarSyncRepository, outbox: Outbox) -> None:
        self.calendar_sync_repo = calendar_sync_repo
        self.outbox = outbox

    async def enqueue(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        if await self.calendar_sync_repo.get_active_calendar(tutor_id) is not None:
            await self.outbox.enqueue(lesson_id, SyncLessonCalendar(tutor_id=tutor_id))
