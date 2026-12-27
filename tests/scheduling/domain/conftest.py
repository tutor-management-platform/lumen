from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

import pytest

from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday

WARSAW = ZoneInfo("Europe/Warsaw")
NEW_YORK = ZoneInfo("America/New_York")
TUESDAY = date(2026, 9, 1)
BEFORE_ALL = datetime(2026, 8, 30, 12, 0, tzinfo=UTC)


@pytest.fixture
def make_rule():
    def build(**overrides) -> RecurrenceRule:
        defaults = {
            "weekdays": (Weekday.TU,),
            "interval_weeks": 1,
            "start_time": time(18, 0),
            "timezone": WARSAW,
            "first_date": TUESDAY,
            "end": 3,
        }
        return RecurrenceRule.starting(**(defaults | overrides))

    return build


def local_dates(rule: RecurrenceRule) -> list[date]:
    return [start.astimezone(rule.timezone).date() for start in rule.starts]


def warsaw(month: int, day: int, hour: int = 18, minute: int = 0, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=WARSAW)
