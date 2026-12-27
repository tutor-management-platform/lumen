from dataclasses import dataclass
from datetime import date, time

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetCurrentUserUseCase, GetTutorProfileUseCase
from lumen.scheduling.application.lessons import LessonFields, resolve_price
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.scheduling.domain.series import (
    LessonSeries,
    LessonSeriesSummary,
    RecurrenceRule,
    Weekday,
)
from lumen.shared.domain.ids import LessonSeriesId, UserId
from lumen.shared.errors import ScheduleConflictError
from lumen.workspace.application.workspaces import GetWorkspaceUseCase


class CreateLessonSeriesCommand(LessonFields):
    weekdays: tuple[Weekday, ...]
    interval_weeks: int
    start_time: time
    first_date: date
    end: date | int


@dataclass(frozen=True, slots=True)
class CreateLessonSeriesUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    get_user: GetCurrentUserUseCase
    get_workspace: GetWorkspaceUseCase
    get_profile: GetTutorProfileUseCase

    async def __call__(
        self, tutor_id: UserId, command: CreateLessonSeriesCommand, skip_conflicts: bool
    ) -> LessonSeriesSummary:
        user = await self.get_user(tutor_id)
        price = await resolve_price(tutor_id, command, self.get_workspace, self.get_profile)
        series = LessonSeries(
            tutor_id=tutor_id,
            workspace_id=command.workspace_id,
            title=command.title,
            description=command.description,
            meeting_url=command.meeting_url or None,
            rule=RecurrenceRule.starting(
                weekdays=command.weekdays,
                interval_weeks=command.interval_weeks,
                start_time=command.start_time,
                timezone=user.timezone,
                first_date=command.first_date,
                end=command.end,
            ),
            duration_minutes=command.duration_minutes,
            price=price,
        )

        lessons = series.lessons()
        conflicts = await self.lesson_repo.find_conflicts(lessons)
        taken = {conflict.scheduled_start for conflict in conflicts}
        free = [lesson for lesson in lessons if lesson.scheduled_start not in taken]
        if conflicts and not (skip_conflicts and free):
            raise ScheduleConflictError(conflicts)

        await self.series_repo.create(series)
        await self.lesson_repo.create_many(free)
        summary = await self.series_repo.get_for_tutor(tutor_id, series.id)
        await self.uow.commit()

        return summary


@dataclass(frozen=True, slots=True)
class GetLessonSeriesUseCase:
    series_repo: LessonSeriesRepository

    async def __call__(self, tutor_id: UserId, series_id: LessonSeriesId) -> LessonSeriesSummary:
        return await self.series_repo.get_for_tutor(tutor_id, series_id)


@dataclass(frozen=True, slots=True)
class ListLessonSeriesUseCase:
    series_repo: LessonSeriesRepository

    async def __call__(self, tutor_id: UserId) -> list[LessonSeriesSummary]:
        return await self.series_repo.list_for_tutor(tutor_id)
