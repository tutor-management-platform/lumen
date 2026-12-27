from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from pydantic import BaseModel, ConfigDict, Field
from uuid6 import uuid7

from lumen.scheduling.domain.lesson import Lesson
from lumen.shared.domain.ids import LessonSeriesId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError


class Weekday(StrEnum):
    MO = "MO"
    TU = "TU"
    WE = "WE"
    TH = "TH"
    FR = "FR"
    SA = "SA"
    SU = "SU"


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


class LessonSeries(TimestampMixin):
    model_config = ConfigDict(str_strip_whitespace=True, validate_assignment=True)

    id: LessonSeriesId = Field(default_factory=lambda: LessonSeriesId(uuid7()))
    tutor_id: UserId
    workspace_id: WorkspaceId | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    meeting_url: str | None = None
    rule: RecurrenceRule
    duration_minutes: int = Field(gt=0, le=23 * 60)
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


@dataclass(frozen=True, slots=True)
class LessonSeriesSummary:
    series: LessonSeries
    next_lesson_start: datetime | None
    started_lessons: int
    remaining_lessons: int
