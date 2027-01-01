from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Self
from zoneinfo import ZoneInfo

from dateutil.rrule import rrulestr
from pydantic import BaseModel, ConfigDict, Field

from lumen.shared.errors import InvalidInputError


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
        first_date = next(day for day, start in self.starts_by_date.items() if start >= moment)
        return self.between(first_date, self.last_date)

    def until(self, last_date: date) -> Self:
        return self.between(self.first_date, last_date)

    def between(self, first_date: date, last_date: date) -> Self:
        return self.starting(
            weekdays=self.weekdays,
            interval_weeks=self.interval_weeks,
            start_time=self.start_time,
            timezone=self.timezone,
            first_date=first_date,
            end=last_date,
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
        new_rule = self.model_copy(
            update={
                "weekdays": tuple(new_weekday if day == weekday else day for day in self.weekdays),
                "start_time": time(local.hour, local.minute),
            }
        )
        rule = new_rule.between(first_date, min(self.last_date, first_date + timedelta(weeks=52)))
        if rule.starts_by_date.get(new_date) != new_start:
            raise InvalidInputError(f"A series cannot repeat from {local.isoformat()}")
        return rule

    def changed(
        self,
        now: datetime,
        weekdays: tuple[Weekday, ...],
        interval_weeks: int,
        start_time: time,
        last_date: date,
    ) -> Self:
        week = _monday(self.next_date(now))
        new_rule = self.model_copy(
            update={
                "weekdays": weekdays,
                "interval_weeks": interval_weeks,
                "start_time": start_time,
                "first_date": week,
                "last_date": week + timedelta(weeks=interval_weeks + 1),
            }
        )
        started_dates = {day for day, start in self.starts_by_date.items() if start <= now}
        first_date = next(
            day
            for day, start in new_rule.starts_by_date.items()
            if start > now
            and day not in started_dates
            and (day >= self.first_date or self.weekday_of(start) not in self.weekdays)
        )
        if last_date == self.last_date:
            last_date = min(last_date, first_date + timedelta(weeks=52))
        return new_rule.between(first_date, last_date)

    def next_date(self, now: datetime) -> date:
        latest = max(self.first_date, self.date_of(now)) + timedelta(weeks=self.interval_weeks)
        extended = self.model_copy(update={"last_date": latest})
        return next(day for day, start in extended.starts_by_date.items() if start > now)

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
    def pattern(self) -> tuple[set[Weekday], int, time]:
        return set(self.weekdays), self.interval_weeks, self.start_time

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
