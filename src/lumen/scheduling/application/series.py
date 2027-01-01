from dataclasses import dataclass
from datetime import date, time

from pydantic import MISSING

from lumen.core.db.uow import UnitOfWork
from lumen.identity.application.users import GetCurrentUserUseCase, GetTutorProfileUseCase
from lumen.scheduling.application.calendar import LessonCalendarQueue
from lumen.scheduling.application.lessons import (
    LessonFields,
    UpdateLessonCommand,
    UpdateLessonFields,
    apply_changes,
    ensure_active_workspace,
    resolve_price,
    sent_or,
)
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.ports import LessonRepository, LessonSeriesRepository
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import (
    LessonSeries,
    LessonSeriesSummary,
    LessonTemplate,
    SeriesChange,
)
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


class UpdateLessonSeriesCommand(UpdateLessonFields):
    weekdays: tuple[Weekday, ...] | MISSING = MISSING
    interval_weeks: int | MISSING = MISSING
    start_time: time | MISSING = MISSING
    end_date: date | MISSING = MISSING


def changed_template(template: LessonTemplate, command: UpdateLessonFields) -> LessonTemplate:
    return LessonTemplate(
        workspace_id=sent_or(command.workspace_id, template.workspace_id),
        title=sent_or(command.title, template.title),
        description=sent_or(command.description, template.description),
        meeting_url=sent_or(command.meeting_url, template.meeting_url),
        duration_minutes=sent_or(command.duration_minutes, template.duration_minutes),
        price=sent_or(command.price, template.price),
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


async def save_change(
    lesson_repo: LessonRepository,
    series_repo: LessonSeriesRepository,
    series: LessonSeries,
    change: SeriesChange,
    skip_conflicts: bool,
) -> list[Lesson]:
    if change.earlier_series is not None:
        await series_repo.create(change.earlier_series)
        await lesson_repo.move_to_series(change.earlier_lesson_ids, change.earlier_series.id)
    await series_repo.update(series)
    await lesson_repo.delete_many(change.deleted_lesson_ids)

    free = await leave_out_taken(
        lesson_repo, change.updated_lessons + change.created_lessons, skip_conflicts
    )
    free_ids = {lesson.id for lesson in free}
    updated_lessons = [lesson for lesson in change.updated_lessons if lesson.id in free_ids]
    created_lessons = [lesson for lesson in change.created_lessons if lesson.id in free_ids]
    await lesson_repo.delete_many(
        [lesson.id for lesson in change.updated_lessons if lesson.id not in free_ids]
    )
    if updated_lessons:
        await lesson_repo.update_many(updated_lessons)
    if created_lessons:
        await lesson_repo.create_many(created_lessons)
    return free


def changed_series_ids(series: LessonSeries, change: SeriesChange) -> list[LessonSeriesId]:
    if change.earlier_series is None:
        return [series.id]
    return [series.id, change.earlier_series.id]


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
    calendar_queue: LessonCalendarQueue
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
            template=LessonTemplate(
                workspace_id=command.workspace_id,
                title=command.title,
                description=command.description,
                meeting_url=command.meeting_url,
                duration_minutes=command.duration_minutes,
                price=price,
            ),
        )

        lessons = await leave_out_taken(self.lesson_repo, series.lessons(), skip_conflicts)

        await self.series_repo.create(series)
        await self.lesson_repo.create_many(lessons)
        await self.calendar_queue.enqueue(tutor_id, lesson_ids=[], series_ids=[series.id])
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
class UpdateLessonSeriesUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue
    get_workspace: GetWorkspaceUseCase

    async def __call__(
        self,
        tutor_id: UserId,
        series_id: LessonSeriesId,
        command: UpdateLessonSeriesCommand,
        skip_conflicts: bool,
    ) -> LessonSeriesSummary:
        series = await self.series_repo.get_for_update(tutor_id, series_id)
        lessons = await self.lesson_repo.list_for_update(series_id)
        template = changed_template(series.template, command)
        await ensure_active_workspace(tutor_id, template.workspace_id, self.get_workspace)

        change = series.change(
            lessons,
            utcnow(),
            weekdays=sent_or(command.weekdays, series.rule.weekdays),
            interval_weeks=sent_or(command.interval_weeks, series.rule.interval_weeks),
            start_time=sent_or(command.start_time, series.rule.start_time),
            last_date=sent_or(command.end_date, series.rule.last_date),
            template=template,
        )

        await save_change(self.lesson_repo, self.series_repo, series, change, skip_conflicts)
        await self.calendar_queue.enqueue(
            tutor_id, lesson_ids=[], series_ids=changed_series_ids(series, change)
        )
        summary = await self.series_repo.get_for_tutor(tutor_id, series_id)
        await self.uow.commit()

        return summary


@dataclass(frozen=True, slots=True)
class DeleteLessonSeriesUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue

    async def __call__(
        self, tutor_id: UserId, series_id: LessonSeriesId, keep_lessons: bool
    ) -> None:
        await self.series_repo.get_for_update(tutor_id, series_id)
        lessons = await self.lesson_repo.list_for_update(series_id)

        now = utcnow()
        upcoming_lessons = [lesson for lesson in lessons if not lesson.has_started(now)]
        deleted_lesson_ids = [
            lesson.id
            for lesson in upcoming_lessons
            if not keep_lessons and not lesson.is_chargeable_at(now)
        ]
        await self.lesson_repo.delete_many(deleted_lesson_ids)
        await self.lesson_repo.detach_from_series(
            [lesson.id for lesson in lessons if lesson.id not in deleted_lesson_ids]
        )
        await self.series_repo.delete_if_empty(series_id)
        await self.calendar_queue.enqueue(
            tutor_id,
            lesson_ids=[
                lesson.id
                for lesson in upcoming_lessons
                if lesson.is_series_exception or lesson.id not in deleted_lesson_ids
            ],
            series_ids=[series_id],
        )
        await self.uow.commit()


@dataclass(frozen=True, slots=True)
class UpdateFollowingLessonsUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue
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
        template = changed_template(series.template, command)

        now = utcnow()
        changes_exception = lesson.is_series_exception and not lesson.has_started(now)
        change = series.change_following(
            lesson,
            lessons,
            now,
            scheduled_start=sent_or(command.scheduled_start, lesson.scheduled_start),
            template=template,
        )
        if change.updated_lessons or command.workspace_id is not MISSING:
            await ensure_active_workspace(tutor_id, template.workspace_id, self.get_workspace)

        if changes_exception:
            apply_changes(lesson, command)
            await self.lesson_repo.update(lesson)
        saved_lessons = await save_change(
            self.lesson_repo, self.series_repo, series, change, skip_conflicts
        )
        await self.calendar_queue.enqueue(
            tutor_id,
            lesson_ids=[lesson.id] if changes_exception else [],
            series_ids=changed_series_ids(series, change),
        )
        await self.uow.commit()

        if changes_exception or lesson in saved_lessons:
            return lesson
        return min(saved_lessons, key=lambda item: item.scheduled_start)


@dataclass(frozen=True, slots=True)
class DeleteFollowingLessonsUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    series_repo: LessonSeriesRepository
    calendar_queue: LessonCalendarQueue

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> None:
        series, lesson, lessons = await lock_series(
            tutor_id, lesson_id, self.lesson_repo, self.series_repo
        )

        deleted_lessons, charged_lessons = series.cut_following(lesson, lessons, utcnow())
        charged_lesson_ids = [item.id for item in charged_lessons]
        deleted_exception_ids = [item.id for item in deleted_lessons if item.is_series_exception]

        await self.lesson_repo.delete_many([item.id for item in deleted_lessons])
        await self.lesson_repo.detach_from_series(charged_lesson_ids)
        await self.series_repo.update(series)
        await self.series_repo.delete_if_empty(series.id)
        await self.calendar_queue.enqueue(
            tutor_id,
            lesson_ids=deleted_exception_ids + charged_lesson_ids,
            series_ids=[series.id],
        )
        await self.uow.commit()
