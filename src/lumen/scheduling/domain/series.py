from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from pydantic import ConfigDict, Field
from uuid6 import uuid7

from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.recurrence import RecurrenceRule
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

MAX_LESSON_MINUTES = 23 * 60


class LessonSeries(TimestampMixin):
    model_config = ConfigDict(str_strip_whitespace=True, validate_assignment=True)

    id: LessonSeriesId = Field(default_factory=lambda: LessonSeriesId(uuid7()))
    tutor_id: UserId
    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    rule: RecurrenceRule
    duration_minutes: int = Field(gt=0, le=MAX_LESSON_MINUTES)
    price: Money | None = None

    def lessons(self) -> list[Lesson]:
        return [
            Lesson(
                tutor_id=self.tutor_id,
                workspace_id=self.workspace_id,
                series_id=self.id,
                title=self.title,
                description=self.description,
                meeting_url=self.meeting_url,
                scheduled_start=start,
                duration_minutes=self.duration_minutes,
                price=self.price,
            )
            for start in self.rule.starts
        ]

    def change_following(
        self,
        lesson: Lesson,
        lessons: Sequence[Lesson],
        now: datetime,
        scheduled_start: datetime,
        workspace_id: WorkspaceId | None,
        title: str | None,
        description: str | None,
        meeting_url: str | None,
        duration_minutes: int,
        price: Money | None,
    ) -> "SeriesChange":
        moves = scheduled_start != lesson.scheduled_start
        if moves:
            _check_move(lesson, now, scheduled_start)

        since = _change_moment(lesson, now)
        following = [
            item
            for item in lessons
            if item.scheduled_start >= since and not item.is_series_exception
        ]
        if not following:
            if lesson.is_series_exception and lesson.scheduled_start >= since:
                return SeriesChange(None, [], [], [])
            raise InvalidInputError("The series has no lessons left to change")
        if duration_minutes > MAX_LESSON_MINUTES:
            raise InvalidInputError(
                f"A lesson of a series lasts up to {MAX_LESSON_MINUTES} minutes, "
                f"not {duration_minutes}"
            )

        earlier = [item for item in lessons if item.scheduled_start < since]
        changes_time = moves or duration_minutes != self.duration_minutes
        splits = any(
            changes_time or item.scheduled_start > now
            for item in earlier
            if not item.is_series_exception
        )
        rule = self.rule
        if moves:
            rule = rule.moved(lesson.scheduled_start, scheduled_start)
        elif splits:
            rule = rule.since(since)
        earlier_series = self._earlier_series(since, rule) if splits else None

        self.workspace_id = workspace_id
        self.title = title
        self.description = description
        self.meeting_url = meeting_url
        self.rule = rule
        self.duration_minutes = duration_minutes
        self.price = price
        self.updated_at = utcnow()

        updated, deleted_ids = self._reschedule(following, lesson.scheduled_start, scheduled_start)
        return SeriesChange(
            earlier_series=earlier_series,
            earlier_lesson_ids=[item.id for item in earlier] if splits else [],
            updated_lessons=updated,
            deleted_lesson_ids=deleted_ids,
        )

    def cut_following(
        self, lesson: Lesson, lessons: Sequence[Lesson], now: datetime
    ) -> list[LessonId]:
        since = _change_moment(lesson, now)
        following_ids = [item.id for item in lessons if item.scheduled_start >= since]
        if not following_ids:
            raise InvalidInputError("The series has no lessons left to delete")
        self.rule = self.rule.before(since)
        self.updated_at = utcnow()
        return following_ids

    def _earlier_series(self, since: datetime, following_rule: RecurrenceRule) -> "LessonSeries":
        rule = self.rule.before(since)
        if following_rule.first_date <= rule.last_date:
            raise InvalidInputError(
                f"The lessons must move to a date after {rule.last_date}, "
                f"not to {following_rule.first_date}"
            )
        return self.model_copy(update={"id": LessonSeriesId(uuid7()), "rule": rule})

    def _reschedule(
        self, lessons: Sequence[Lesson], old_start: datetime, new_start: datetime
    ) -> tuple[list[Lesson], list[LessonId]]:
        starts = self.rule.starts_by_date
        updated = []
        deleted_ids = []
        for lesson in lessons:
            start = starts.get(self.rule.moved_date(lesson.scheduled_start, old_start, new_start))
            if start is None:
                deleted_ids.append(lesson.id)
                continue
            lesson.update(
                workspace_id=self.workspace_id,
                title=self.title,
                description=self.description,
                meeting_url=self.meeting_url,
                scheduled_start=start,
                duration_minutes=self.duration_minutes,
                price=self.price,
            )
            updated.append(lesson)
        return updated, deleted_ids


def _change_moment(lesson: Lesson, now: datetime) -> datetime:
    return max(lesson.scheduled_start, now + datetime.resolution)


def _check_move(lesson: Lesson, now: datetime, new_start: datetime) -> None:
    if lesson.is_series_exception or lesson.scheduled_start <= now:
        raise InvalidInputError("Only a regular lesson that has not started moves the series")
    if new_start <= now:
        raise InvalidInputError("The lessons of a series cannot move to the past")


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
