from dataclasses import dataclass
from datetime import date, time

from pydantic import MISSING

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetCurrentUserUseCase, GetTutorProfileUseCase
from lumen.scheduling.application.lessons import (
    LessonFields,
    UpdateLessonCommand,
    apply_changes,
    resolve_price,
    sent_or,
)
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonDetails, LessonSeries, LessonSeriesSummary
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError, ScheduleConflictError
from lumen.workspace.application.workspaces import GetWorkspaceUseCase


class CreateLessonSeriesCommand(LessonFields):
    weekdays: tuple[Weekday, ...]
    interval_weeks: int
    start_time: time
    first_date: date
    end: date | int


def changed_details(details: LessonDetails, command: UpdateLessonCommand) -> LessonDetails:
    return LessonDetails(
        workspace_id=sent_or(command.workspace_id, details.workspace_id),
        title=sent_or(command.title, details.title),
        description=sent_or(command.description, details.description),
        meeting_url=sent_or(command.meeting_url, details.meeting_url),
        duration_minutes=sent_or(command.duration_minutes, details.duration_minutes),
        price=sent_or(command.price, details.price),
    )


async def leave_out_taken(
    lesson_repo: LessonRepository, lessons: list[Lesson], skip_conflicts: bool
) -> list[Lesson]:
    conflicts = await lesson_repo.find_conflicts(lessons)
    taken = {conflict.scheduled_start for conflict in conflicts}
    free = [lesson for lesson in lessons if lesson.scheduled_start not in taken]
    if conflicts and not (skip_conflicts and free):
        raise ScheduleConflictError(conflicts)
    return free


async def lock_series(
    tutor_id: UserId,
    lesson_id: LessonId,
    lesson_repo: LessonRepository,
    series_repo: LessonSeriesRepository,
) -> tuple[LessonSeries, Lesson, list[Lesson]]:
    series_id = (await lesson_repo.get_for_tutor(tutor_id, lesson_id)).series_id
    if series_id is None:
        raise InvalidInputError("The lesson does not belong to a series")

    series = await series_repo.get_for_update(tutor_id, series_id)
    lessons = await lesson_repo.list_for_update(series_id)
    for lesson in lessons:
        if lesson.id == lesson_id:
            return series, lesson, lessons
    raise ResourceNotFoundError("Lesson", lesson_id)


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
            rule=RecurrenceRule.starting(
                weekdays=command.weekdays,
                interval_weeks=command.interval_weeks,
                start_time=command.start_time,
                timezone=user.timezone,
                first_date=command.first_date,
                end=command.end,
            ),
            details=LessonDetails(
                workspace_id=command.workspace_id,
                title=command.title,
                description=command.description,
                meeting_url=command.meeting_url or None,
                duration_minutes=command.duration_minutes,
                price=price,
            ),
        )

        lessons = await leave_out_taken(self.lesson_repo, series.lessons(), skip_conflicts)

        await self.series_repo.create(series)
        await self.lesson_repo.create_many(lessons)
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


@dataclass(frozen=True, slots=True)
class UpdateFollowingLessonsUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    get_workspace: GetWorkspaceUseCase

    async def __call__(
        self,
        tutor_id: UserId,
        lesson_id: LessonId,
        command: UpdateLessonCommand,
        skip_conflicts: bool,
    ) -> Lesson:
        series, lesson, lessons = await lock_series(
            tutor_id, lesson_id, self.lesson_repo, self.series_repo
        )
        if command.workspace_id is not MISSING and command.workspace_id is not None:
            await self.get_workspace(tutor_id, command.workspace_id)

        now = utcnow()
        changes_exception = lesson.is_series_exception and not lesson.has_started(now)
        change = series.change_following(
            lesson,
            lessons,
            now,
            scheduled_start=sent_or(command.scheduled_start, lesson.scheduled_start),
            details=changed_details(series.details, command),
        )

        if change.earlier_series is not None:
            await self.series_repo.create(change.earlier_series)
            await self.lesson_repo.move_to_series(
                change.earlier_lesson_ids, change.earlier_series.id
            )
        await self.series_repo.update(series)
        await self.lesson_repo.delete_many(change.deleted_lesson_ids)
        if changes_exception:
            apply_changes(lesson, command)
            await self.lesson_repo.update(lesson)
        free = await leave_out_taken(self.lesson_repo, change.updated_lessons, skip_conflicts)
        free_ids = {item.id for item in free}
        await self.lesson_repo.delete_many(
            [item.id for item in change.updated_lessons if item.id not in free_ids]
        )
        if free:
            await self.lesson_repo.update_many(free)
        await self.uow.commit()

        if changes_exception or lesson.id in free_ids:
            return lesson
        return min(free, key=lambda item: item.scheduled_start)


@dataclass(frozen=True, slots=True)
class DeleteFollowingLessonsUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        series, lesson, lessons = await lock_series(
            tutor_id, lesson_id, self.lesson_repo, self.series_repo
        )

        await self.lesson_repo.delete_many(series.cut_following(lesson, lessons, utcnow()))
        await self.series_repo.update(series)
        await self.series_repo.delete_if_empty(series.id)
        await self.uow.commit()
