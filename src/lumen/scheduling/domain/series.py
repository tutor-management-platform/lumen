from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time

from pydantic import BaseModel, ConfigDict, Field, field_validator
from uuid6 import uuid7

from lumen.scheduling.domain.lesson import Lesson, MeetingUrl
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

MAX_LESSON_MINUTES = 23 * 60


class LessonTemplate(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: MeetingUrl = None
    duration_minutes: int = Field(gt=0)
    price: Money | None = None


class LessonSeries(TimestampMixin):
    model_config = ConfigDict(validate_assignment=True)

    id: LessonSeriesId = Field(default_factory=lambda: LessonSeriesId(uuid7()))
    tutor_id: UserId
    rule: RecurrenceRule
    template: LessonTemplate

    @field_validator("template")
    @classmethod
    def _check_duration(cls, template: LessonTemplate) -> LessonTemplate:
        if template.duration_minutes > MAX_LESSON_MINUTES:
            raise ValueError(f"a lesson of a series lasts up to {MAX_LESSON_MINUTES} minutes")
        return template

    def lessons(self) -> list[Lesson]:
        return [self._lesson_at(start) for start in self.rule.starts]

    def change(
        self,
        lessons: Sequence[Lesson],
        now: datetime,
        weekdays: tuple[Weekday, ...],
        interval_weeks: int,
        start_time: time,
        last_date: date,
        template: LessonTemplate,
    ) -> "SeriesChange":
        started_lessons = [item for item in lessons if item.has_started(now)]
        upcoming_by_date = {
            self.rule.date_of(item.scheduled_start): item
            for item in lessons
            if not item.has_started(now) and not item.is_series_exception
        }
        self._check_dates(upcoming_by_date, now, weekdays, start_time, last_date)

        changes_pattern = (set(weekdays), interval_weeks, start_time) != self.rule.pattern
        changes_time = (
            changes_pattern or template.duration_minutes != self.template.duration_minutes
        )
        splits = changes_time and any(not item.is_series_exception for item in started_lessons)
        if changes_pattern or splits:
            rule = self.rule.changed(now, weekdays, interval_weeks, start_time, last_date)
        else:
            rule = self.rule.until(last_date)
        earlier_series = self._earlier_series(_right_after(now), rule) if splits else None
        earlier_lesson_ids = [item.id for item in started_lessons] if splits else []

        created_starts = self._added_starts(rule, now)
        deleted_lesson_ids = _ids_off_the_rule(upcoming_by_date, rule)
        lessons_left = len(lessons) - len(earlier_lesson_ids) - len(deleted_lesson_ids)
        if not lessons_left and not created_starts:
            raise InvalidInputError("The series would have no lessons left")

        self._update(rule, template)
        return SeriesChange(
            earlier_series=earlier_series,
            earlier_lesson_ids=earlier_lesson_ids,
            updated_lessons=self._update_lessons(upcoming_by_date),
            created_lessons=[self._lesson_at(start) for start in created_starts],
            deleted_lesson_ids=deleted_lesson_ids,
        )

    def change_following(
        self,
        lesson: Lesson,
        lessons: Sequence[Lesson],
        now: datetime,
        scheduled_start: datetime,
        template: LessonTemplate,
    ) -> "SeriesChange":
        moves = scheduled_start != lesson.scheduled_start
        if moves:
            _check_move(lesson, now, scheduled_start)

        since = _change_moment(lesson, now)
        following_lessons = [
            item
            for item in lessons
            if item.scheduled_start >= since and not item.is_series_exception
        ]
        if not following_lessons:
            if lesson.is_series_exception and not lesson.has_started(now):
                return SeriesChange(None, [], [], [], [])
            raise InvalidInputError("The series has no lessons left to change")
        if template.duration_minutes > MAX_LESSON_MINUTES:
            raise InvalidInputError(
                f"A lesson of a series lasts up to {MAX_LESSON_MINUTES} minutes, "
                f"not {template.duration_minutes}"
            )

        earlier_lessons = [item for item in lessons if item.scheduled_start < since]
        changes_time = moves or template.duration_minutes != self.template.duration_minutes
        splits = any(
            changes_time or not item.has_started(now)
            for item in earlier_lessons
            if not item.is_series_exception
        )
        rule = self.rule
        if moves:
            rule = rule.moved(lesson.scheduled_start, scheduled_start)
        elif splits:
            rule = rule.since(since)
        earlier_series = self._earlier_series(since, rule) if splits else None
        following_by_date = {
            rule.moved_date(item.scheduled_start, lesson.scheduled_start, scheduled_start): item
            for item in following_lessons
        }
        deleted_lesson_ids = _ids_off_the_rule(following_by_date, rule)
        moved_weekday = self.rule.weekday_of(lesson.scheduled_start)
        if any(
            self.rule.weekday_of(item.scheduled_start) != moved_weekday
            for item in following_lessons
            if item.id in deleted_lesson_ids
        ):
            raise InvalidInputError("The move would delete lessons of the other days of the series")

        self._update(rule, template)
        return SeriesChange(
            earlier_series=earlier_series,
            earlier_lesson_ids=[item.id for item in earlier_lessons] if splits else [],
            updated_lessons=self._update_lessons(following_by_date),
            created_lessons=[],
            deleted_lesson_ids=deleted_lesson_ids,
        )

    def cut_following(
        self, lesson: Lesson, lessons: Sequence[Lesson], now: datetime
    ) -> tuple[list[Lesson], list[Lesson]]:
        since = _change_moment(lesson, now)
        following_lessons = [item for item in lessons if item.scheduled_start >= since]
        charged_lessons = [item for item in following_lessons if item.is_chargeable_at(now)]
        deleted_lessons = [item for item in following_lessons if not item.is_chargeable_at(now)]
        if not deleted_lessons:
            raise InvalidInputError("The series has no lessons left to delete")
        self._update(self.rule.before(since), self.template)
        return deleted_lessons, charged_lessons

    def end(self, remaining_lessons: Sequence[Lesson], now: datetime) -> None:
        remaining_starts = [
            item.scheduled_start for item in remaining_lessons if item.series_id == self.id
        ]
        self._update(self.rule.before(_right_after(max([now, *remaining_starts]))), self.template)

    def _check_dates(
        self,
        upcoming_dates: Collection[date],
        now: datetime,
        weekdays: tuple[Weekday, ...],
        start_time: time,
        last_date: date,
    ) -> None:
        today = self.rule.date_of(now)
        if last_date != self.rule.last_date and last_date < today:
            raise InvalidInputError(f"The series cannot end on {last_date}, before today")
        moves_today = today in upcoming_dates and self.rule.weekday_of(now) in weekdays
        if moves_today and datetime.combine(today, start_time, self.rule.timezone) <= now:
            raise InvalidInputError(f"The lesson of today cannot move to {start_time:%H:%M}")

    def _earlier_series(self, since: datetime, following_rule: RecurrenceRule) -> "LessonSeries":
        rule = self.rule.before(since)
        if following_rule.first_date <= rule.last_date:
            raise InvalidInputError(
                f"The lessons must move to a date after {rule.last_date}, "
                f"not to {following_rule.first_date}"
            )
        return self.model_copy(update={"id": LessonSeriesId(uuid7()), "rule": rule})

    def _added_starts(self, new_rule: RecurrenceRule, now: datetime) -> list[datetime]:
        old_dates = self.rule.starts_by_date
        return [
            start
            for day, start in new_rule.starts_by_date.items()
            if start > now and day not in old_dates
        ]

    def _update(self, rule: RecurrenceRule, template: LessonTemplate) -> None:
        self.rule = rule
        self.template = template
        self.updated_at = utcnow()

    def _update_lessons(self, lessons_by_date: Mapping[date, Lesson]) -> list[Lesson]:
        starts = self.rule.starts_by_date
        updated_lessons = []
        for day, lesson in lessons_by_date.items():
            if day in starts:
                lesson.update(scheduled_start=starts[day], **dict(self.template))
                updated_lessons.append(lesson)
        return updated_lessons

    def _lesson_at(self, start: datetime) -> Lesson:
        return Lesson(
            tutor_id=self.tutor_id,
            series_id=self.id,
            scheduled_start=start,
            **dict(self.template),
        )


def _right_after(moment: datetime) -> datetime:
    return moment + datetime.resolution


def _change_moment(lesson: Lesson, now: datetime) -> datetime:
    return max(lesson.scheduled_start, _right_after(now))


def _check_move(lesson: Lesson, now: datetime, new_start: datetime) -> None:
    if lesson.is_series_exception or lesson.has_started(now):
        raise InvalidInputError("Only a regular lesson that has not started moves the series")
    if new_start <= now:
        raise InvalidInputError("The lessons of a series cannot move to the past")


def _ids_off_the_rule(
    lessons_by_date: Mapping[date, Lesson], rule: RecurrenceRule
) -> list[LessonId]:
    starts = rule.starts_by_date
    return [lesson.id for day, lesson in lessons_by_date.items() if day not in starts]


@dataclass(frozen=True, slots=True)
class SeriesChange:
    earlier_series: LessonSeries | None
    earlier_lesson_ids: list[LessonId]
    updated_lessons: list[Lesson]
    created_lessons: list[Lesson]
    deleted_lesson_ids: list[LessonId]


@dataclass(frozen=True, slots=True)
class LessonSeriesSummary:
    series: LessonSeries
    next_lesson_start: datetime | None
    started_lessons: int
    remaining_lessons: int
