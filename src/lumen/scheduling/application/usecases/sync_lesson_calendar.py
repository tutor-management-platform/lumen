from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.usecase import UseCase
from lumen.scheduling.application.calendar import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
    SetUpCalendar,
)
from lumen.scheduling.domain.entities import Lesson, LessonStatus
from lumen.scheduling.domain.interfaces.repositories import (
    CalendarSyncRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.workspace.domain.entities import Workspace


class SyncLessonCalendarUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        calendar_sync_repo: CalendarSyncRepository,
        lesson_repo: LessonRepository,
        outbox: Outbox,
        get_workspace: UseCase[[UserId, WorkspaceId], Workspace],
        get_access_token: UseCase[[UserId], str | None],
        calendar_provider: CalendarProvider,
    ) -> None:
        self.uow = uow
        self.calendar_sync_repo = calendar_sync_repo
        self.lesson_repo = lesson_repo
        self.outbox = outbox
        self.get_workspace = get_workspace
        self.get_access_token = get_access_token
        self.calendar_provider = calendar_provider

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        await self._sync(tutor_id, lesson_id)
        await self.uow.commit()

    async def _sync(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        calendar_id = await self.calendar_sync_repo.get_active_calendar(tutor_id)
        if calendar_id is None:
            return

        access_token = await self.get_access_token(tutor_id)
        if access_token is None:
            await self.calendar_sync_repo.pause(tutor_id)
            return

        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.status is LessonStatus.CANCELLED:
            await self.calendar_provider.delete_event(access_token, calendar_id, lesson_id.hex)
            await self.calendar_sync_repo.delete_event(lesson_id)
            return

        event = await self._event(lesson)
        try:
            if await self.calendar_sync_repo.get_event_calendar(lesson.id) == calendar_id:
                await self.calendar_provider.update_event(access_token, calendar_id, event)
            else:
                await self.calendar_provider.insert_event(access_token, calendar_id, event)
                await self.calendar_sync_repo.save_event(lesson.id, calendar_id)
        except CalendarNotFoundError:
            await self.calendar_sync_repo.delete_calendar(tutor_id, calendar_id)
            await self.outbox.enqueue(tutor_id, SetUpCalendar())

    async def _event(self, lesson: Lesson) -> CalendarEvent:
        return CalendarEvent(
            id=lesson.id.hex,
            summary=await self._summary(lesson),
            description=lesson.description,
            location=lesson.meeting_url,
            start=lesson.scheduled_start,
            end=lesson.scheduled_end,
        )

    async def _summary(self, lesson: Lesson) -> str:
        if lesson.title:
            return lesson.title
        if lesson.workspace_id is not None:
            return (await self.get_workspace(lesson.tutor_id, lesson.workspace_id)).name
        return "Lesson"
