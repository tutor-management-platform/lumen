from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from pydantic import BaseModel, ConfigDict, Field
from uuid6 import uuid7

from lumen.scheduling.domain.lesson import Lesson
from lumen.shared.domain.ids import LessonId, LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

MAX_LESSON_MINUTES = 23 * 60


class Weekday(StrEnum):
    MO = "MO"
    TU = "TU"
    WE = "WE"
    TH = "TH"
    FR = "FR"
    SA = "SA"
    SU = "SU"


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


class RecurrenceRule(BaseModel):
    model_config = ConfigDict(frozen=True)

    weekdays: tuple[Weekday, ...] = Field(min_length=1)
    interval_weeks: int = Field(ge=1, le=4)
    start_time: time
    timezone: ZoneInfo
    first_date: date
    last_date: date

    @classmethod
    def starting(
        cls,
        weekdays: tuple[Weekday, ...],
        interval_weeks: int,
        start_time: time,
        timezone: ZoneInfo,
        first_date: date,
        end: date | int,
    ) -> Self:
        first_lesson = first_date + timedelta(
            days=min((list(Weekday).index(day) - first_date.weekday()) % 7 for day in weekdays)
        )
        longest = cls(
            weekdays=tuple(day for day in Weekday if day in weekdays),
            interval_weeks=interval_weeks,
            start_time=start_time,
            timezone=timezone,
            first_date=first_lesson,
            last_date=first_lesson + timedelta(weeks=52),
        )
        if longest.dtstart.astimezone(UTC).astimezone(timezone).time() != start_time:
            raise InvalidInputError(f"{start_time:%H:%M} does not exist on {first_lesson}")
        if isinstance(end, int):
            starts = longest.starts
            if not 1 <= end <= len(starts):
                raise InvalidInputError(
                    f"A series of 52 weeks has from 1 to {len(starts)} lessons, not {end}"
                )
            end = starts[end - 1].astimezone(timezone).date()
        if not first_lesson <= end <= longest.last_date:
            raise InvalidInputError(
                f"The series must end from {first_lesson} to {longest.last_date}, not on {end}"
            )
        return longest.model_copy(update={"last_date": end})

    @classmethod
    def parse(cls, rrule: str, dtstart: datetime, timezone: ZoneInfo) -> Self:
        parts = dict(part.split("=") for part in rrule.split(";"))
        first_lesson = dtstart.astimezone(timezone)
        return cls(
            weekdays=tuple(Weekday(day) for day in parts["BYDAY"].split(",")),
            interval_weeks=int(parts["INTERVAL"]),
            start_time=first_lesson.time(),
            timezone=timezone,
            first_date=first_lesson.date(),
            last_date=datetime.fromisoformat(parts["UNTIL"]).astimezone(timezone).date(),
        )

    def before(self, moment: datetime) -> Self:
        dates = [day for day, start in self.starts_by_date.items() if start < moment]
        return self.model_copy(update={"last_date": dates[-1] if dates else self.first_date})

    def since(self, moment: datetime) -> Self:
        return self.starting(
            weekdays=self.weekdays,
            interval_weeks=self.interval_weeks,
            start_time=self.start_time,
            timezone=self.timezone,
            first_date=next(day for day, start in self.starts_by_date.items() if start >= moment),
            end=self.last_date,
        )

    def moved(self, start: datetime, new_start: datetime) -> Self:
        weekday, new_weekday = self.weekday_of(start), self.weekday_of(new_start)
        new_date = self.date_of(new_start)
        if new_weekday != weekday and new_weekday in self.weekdays:
            raise InvalidInputError(f"The series already has lessons on {new_weekday}")
        if new_date > self.last_date:
            raise InvalidInputError(f"The series ends on {self.last_date}, before {new_date}")
        local = new_start.astimezone(self.timezone)
        first_date = min(
            self.moved_date(item, start, new_start) for item in self.starts if item >= start
        )
        rule = self.starting(
            weekdays=tuple(new_weekday if day == weekday else day for day in self.weekdays),
            interval_weeks=self.interval_weeks,
            start_time=time(local.hour, local.minute),
            timezone=self.timezone,
            first_date=first_date,
            end=min(self.last_date, first_date + timedelta(weeks=52)),
        )
        if rule.starts_by_date.get(new_date) != new_start:
            raise InvalidInputError(f"A series cannot repeat from {local.isoformat()}")
        return rule

    def moved_date(self, moment: datetime, start: datetime, new_start: datetime) -> date:
        old_date, new_date = self.date_of(start), self.date_of(new_start)
        if self.weekday_of(moment) == self.weekday_of(start):
            return self.date_of(moment) + (new_date - old_date)
        weeks = (_monday(new_date) - _monday(old_date)).days // 7
        return self.date_of(moment) + timedelta(weeks=weeks % self.interval_weeks)

    def weekday_of(self, moment: datetime) -> Weekday:
        return list(Weekday)[self.date_of(moment).weekday()]

    def date_of(self, moment: datetime) -> date:
        return moment.astimezone(self.timezone).date()

    @property
    def rrule(self) -> str:
        until = datetime.combine(self.last_date, time(23, 59, 59), self.timezone).astimezone(UTC)
        return (
            f"FREQ=WEEKLY;INTERVAL={self.interval_weeks};BYDAY={','.join(self.weekdays)}"
            f";UNTIL={until:%Y%m%dT%H%M%SZ}"
        )

    @property
    def dtstart(self) -> datetime:
        return datetime.combine(self.first_date, self.start_time, self.timezone)

    @property
    def starts(self) -> list[datetime]:
        return [start.astimezone(UTC) for start in rrulestr(self.rrule, dtstart=self.dtstart)]

    @property
    def starts_by_date(self) -> dict[date, datetime]:
        return {self.date_of(start): start for start in self.starts}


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
