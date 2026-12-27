from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator
from uuid6 import uuid7

from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.recurrence import RecurrenceRule
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

MAX_LESSON_MINUTES = 23 * 60


class LessonDetails(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    duration_minutes: int = Field(gt=0)
    price: Money | None = None


class LessonSeries(TimestampMixin):
    model_config = ConfigDict(validate_assignment=True)

    id: LessonSeriesId = Field(default_factory=lambda: LessonSeriesId(uuid7()))
    tutor_id: UserId
    rule: RecurrenceRule
    details: LessonDetails

    @field_validator("details")
    @classmethod
    def _check_duration(cls, details: LessonDetails) -> LessonDetails:
        if details.duration_minutes > MAX_LESSON_MINUTES:
            raise ValueError(f"a lesson of a series lasts up to {MAX_LESSON_MINUTES} minutes")
        return details

    def lessons(self) -> list[Lesson]:
        return [self._lesson_at(start) for start in self.rule.starts]

    def change_following(
        self,
        lesson: Lesson,
        lessons: Sequence[Lesson],
        now: datetime,
        scheduled_start: datetime,
        details: LessonDetails,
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
                return SeriesChange(None, [], [], [])
            raise InvalidInputError("The series has no lessons left to change")
        if details.duration_minutes > MAX_LESSON_MINUTES:
            raise InvalidInputError(
                f"A lesson of a series lasts up to {MAX_LESSON_MINUTES} minutes, "
                f"not {details.duration_minutes}"
            )

        earlier_lessons = [item for item in lessons if item.scheduled_start < since]
        changes_time = moves or details.duration_minutes != self.details.duration_minutes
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

        self._update(rule, details)
        return SeriesChange(
            earlier_series=earlier_series,
            earlier_lesson_ids=[item.id for item in earlier_lessons] if splits else [],
            updated_lessons=self._update_lessons(following_by_date),
            deleted_lesson_ids=_ids_off_the_rule(following_by_date, rule),
        )

    def cut_following(
        self, lesson: Lesson, lessons: Sequence[Lesson], now: datetime
    ) -> list[LessonId]:
        since = _change_moment(lesson, now)
        following_lesson_ids = [item.id for item in lessons if item.scheduled_start >= since]
        if not following_lesson_ids:
            raise InvalidInputError("The series has no lessons left to delete")
        self._update(self.rule.before(since), self.details)
        return following_lesson_ids

    def _earlier_series(self, since: datetime, following_rule: RecurrenceRule) -> "LessonSeries":
        rule = self.rule.before(since)
        if following_rule.first_date <= rule.last_date:
            raise InvalidInputError(
                f"The lessons must move to a date after {rule.last_date}, "
                f"not to {following_rule.first_date}"
            )
        return self.model_copy(update={"id": LessonSeriesId(uuid7()), "rule": rule})

    def _update(self, rule: RecurrenceRule, details: LessonDetails) -> None:
        self.rule = rule
        self.details = details
        self.updated_at = utcnow()

    def _update_lessons(self, lessons_by_date: Mapping[date, Lesson]) -> list[Lesson]:
        starts = self.rule.starts_by_date
        updated_lessons = []
        for day, lesson in lessons_by_date.items():
            if day in starts:
                lesson.update(scheduled_start=starts[day], **dict(self.details))
                updated_lessons.append(lesson)
        return updated_lessons

    def _lesson_at(self, start: datetime) -> Lesson:
        return Lesson(
            tutor_id=self.tutor_id,
            series_id=self.id,
            scheduled_start=start,
            **dict(self.details),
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
    deleted_lesson_ids: list[LessonId]


@dataclass(frozen=True, slots=True)
class LessonSeriesSummary:
    series: LessonSeries
    next_lesson_start: datetime | None
    started_lessons: int
    remaining_lessons: int
