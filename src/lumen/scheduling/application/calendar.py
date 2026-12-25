from pydantic import BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.usecase import UseCase
from lumen.identity.domain.entities import User
from lumen.scheduling.application.ports import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
)
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.ports import CalendarSyncRepository, LessonRepository
from lumen.shared.domain.ids import LessonId, UserId, WorkspaceId
from lumen.workspace.domain.workspace import Workspace

CALENDAR_NAME = "Lumen"


class SyncLessonCalendar(BaseModel):
    tutor_id: UserId


class SetUpCalendar(BaseModel):
    pass


class LessonCalendarQueue:
    def __init__(self, calendar_sync_repo: CalendarSyncRepository, outbox: Outbox) -> None:
        self.calendar_sync_repo = calendar_sync_repo
        self.outbox = outbox

    async def enqueue(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        if await self.calendar_sync_repo.get_active_calendar(tutor_id) is not None:
            await self.outbox.enqueue(lesson_id, SyncLessonCalendar(tutor_id=tutor_id))


class SetUpCalendarUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        calendar_sync_repo: CalendarSyncRepository,
        lesson_repo: LessonRepository,
        outbox: Outbox,
        get_access_token: UseCase[[UserId], str | None],
        get_user: UseCase[[UserId], User],
        calendar_provider: CalendarProvider,
    ) -> None:
        self.uow = uow
        self.calendar_sync_repo = calendar_sync_repo
        self.lesson_repo = lesson_repo
        self.outbox = outbox
        self.get_access_token = get_access_token
        self.get_user = get_user
        self.calendar_provider = calendar_provider

    async def __call__(self, tutor_id: UserId) -> None:
        await self._set_up(tutor_id)
        await self.uow.commit()

    async def _set_up(self, tutor_id: UserId) -> None:
        access_token = await self.get_access_token(tutor_id)
        if access_token is None:
            await self.calendar_sync_repo.pause(tutor_id)
            return

        if await self.calendar_sync_repo.get_active_calendar(tutor_id) is not None:
            return

        calendar_id = await self.calendar_sync_repo.get_calendar(tutor_id)
        if calendar_id is None:
            user = await self.get_user(tutor_id)
            calendar_id = await self.calendar_provider.create_calendar(
                access_token, CALENDAR_NAME, user.timezone.key
            )

        await self.calendar_sync_repo.activate(tutor_id, calendar_id)
        for lesson_id in await self.lesson_repo.list_upcoming_ids(tutor_id):
            await self.outbox.enqueue(lesson_id, SyncLessonCalendar(tutor_id=tutor_id))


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
