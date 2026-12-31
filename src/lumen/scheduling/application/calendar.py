from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from pydantic import BaseModel

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.identity.application.integrations import GetProviderAccessTokenUseCase
from lumen.identity.application.users import GetCurrentUserUseCase
from lumen.scheduling.application.ports import (
    CalendarEvent,
    CalendarNotFoundError,
    CalendarProvider,
)
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.ports import (
    CalendarEventRepository,
    CalendarSyncRepository,
    LessonRepository,
    LessonSeriesRepository,
)
from lumen.scheduling.domain.recurrence import RecurrenceRule
from lumen.scheduling.domain.series import LessonTemplate
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId
from lumen.workspace.application.workspaces import GetWorkspaceUseCase

CALENDAR_NAME = "Lumen"


class SyncLessonCalendar(BaseModel):
    tutor_id: UserId


class SetUpCalendar(BaseModel):
    pass


class SyncSeriesCalendar(BaseModel):
    tutor_id: UserId


async def event_summary(
    tutor_id: UserId, lesson: Lesson | LessonTemplate, get_workspace: GetWorkspaceUseCase
) -> str:
    if lesson.title:
        return lesson.title
    if lesson.workspace_id is not None:
        return (await get_workspace(tutor_id, lesson.workspace_id)).name
    return "Lesson"


def recurrence_lines(rule: RecurrenceRule, lesson_starts: Sequence[datetime]) -> list[str]:
    lines = [f"RRULE:{rule.rrule}"]
    missing_dates = [
        day
        for day, start in rule.starts_by_date.items()
        if start > lesson_starts[0] and start not in lesson_starts
    ]
    if missing_dates:
        dates = ",".join(f"{day:%Y%m%d}T{rule.start_time:%H%M%S}" for day in missing_dates)
        lines.append(f"EXDATE;TZID={rule.timezone.key}:{dates}")
    return lines


@dataclass(frozen=True, slots=True)
class LessonCalendarQueue:
    calendar_sync_repo: CalendarSyncRepository
    outbox: Outbox

    async def enqueue_lesson(self, lesson: Lesson) -> None:
        series_ids = [lesson.series_id] if lesson.series_id is not None else []
        await self.enqueue(lesson.tutor_id, [lesson.id], series_ids)

    async def enqueue(
        self,
        tutor_id: UserId,
        lesson_ids: Iterable[LessonId],
        series_ids: Iterable[LessonSeriesId],
    ) -> None:
        if await self.calendar_sync_repo.get_active_calendar(tutor_id) is None:
            return
        for lesson_id in lesson_ids:
            await self.outbox.enqueue(lesson_id, SyncLessonCalendar(tutor_id=tutor_id))
        for series_id in series_ids:
            await self.outbox.enqueue(series_id, SyncSeriesCalendar(tutor_id=tutor_id))


@dataclass(frozen=True, slots=True)
class SetUpCalendarUseCase:
    uow: UnitOfWork
    calendar_sync_repo: CalendarSyncRepository
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    outbox: Outbox
    get_access_token: GetProviderAccessTokenUseCase
    get_user: GetCurrentUserUseCase
    calendar_provider: CalendarProvider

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
        for series_id in await self.series_repo.list_upcoming_ids(tutor_id):
            await self.outbox.enqueue(series_id, SyncSeriesCalendar(tutor_id=tutor_id))


@dataclass(frozen=True, slots=True)
class CalendarEventSender:
    calendar_sync_repo: CalendarSyncRepository
    event_repo: CalendarEventRepository
    outbox: Outbox
    get_access_token: GetProviderAccessTokenUseCase
    calendar_provider: CalendarProvider

    async def __call__(
        self, tutor_id: UserId, owner_id: LessonId | LessonSeriesId, event: CalendarEvent | None
    ) -> None:
        calendar_id = await self.calendar_sync_repo.get_active_calendar(tutor_id)
        if calendar_id is None:
            return

        access_token = await self.get_access_token(tutor_id)
        if access_token is None:
            await self.calendar_sync_repo.pause(tutor_id)
            return

        if event is None:
            await self.calendar_provider.delete_event(access_token, calendar_id, owner_id.hex)
            await self.event_repo.delete(owner_id)
            return

        try:
            if await self.event_repo.get_calendar(owner_id) == calendar_id:
                await self.calendar_provider.update_event(access_token, calendar_id, event)
            else:
                await self.calendar_provider.insert_event(access_token, calendar_id, event)
                await self.event_repo.save(owner_id, calendar_id)
        except CalendarNotFoundError:
            await self.calendar_sync_repo.delete_calendar(tutor_id, calendar_id)
            await self.outbox.enqueue(tutor_id, SetUpCalendar())


@dataclass(frozen=True, slots=True)
class SyncLessonCalendarUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    get_workspace: GetWorkspaceUseCase
    send_event: CalendarEventSender

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        await self.send_event(tutor_id, lesson_id, await self._event(lesson_id))
        await self.uow.commit()

    async def _event(self, lesson_id: LessonId) -> CalendarEvent | None:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.status is LessonStatus.CANCELLED or lesson.follows_series:
            return None
        return CalendarEvent(
            id=lesson.id.hex,
            summary=await event_summary(lesson.tutor_id, lesson, self.get_workspace),
            description=lesson.description,
            location=lesson.meeting_url,
            start=lesson.scheduled_start,
            end=lesson.scheduled_end,
        )


@dataclass(frozen=True, slots=True)
class SyncSeriesCalendarUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    get_workspace: GetWorkspaceUseCase
    send_event: CalendarEventSender

    async def __call__(self, tutor_id: UserId, series_id: LessonSeriesId) -> None:
        await self.send_event(tutor_id, series_id, await self._event(series_id))
        await self.uow.commit()

    async def _event(self, series_id: LessonSeriesId) -> CalendarEvent | None:
        series = await self.series_repo.get_by_id(series_id)
        lesson_starts = await self.lesson_repo.list_regular_starts(series_id)
        if series is None or not lesson_starts:
            return None
        return CalendarEvent(
            id=series.id.hex,
            summary=await event_summary(series.tutor_id, series.template, self.get_workspace),
            description=series.template.description,
            location=series.template.meeting_url,
            start=lesson_starts[0],
            end=lesson_starts[0] + timedelta(minutes=series.template.duration_minutes),
            time_zone=series.rule.timezone.key,
            recurrence=recurrence_lines(series.rule, lesson_starts),
        )
