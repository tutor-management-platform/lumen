from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import pairwise
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.domain.series import LessonSeries, RecurrenceRule, Weekday
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

WARSAW = ZoneInfo("Europe/Warsaw")
NEW_YORK = ZoneInfo("America/New_York")
TUESDAY = date(2026, 9, 1)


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


class TestWeekdays:
    # GIVEN a rule with two weekdays
    # WHEN the lesson starts are computed
    # THEN each week has a lesson on both days, in order
    def test_puts_a_lesson_on_every_weekday_of_the_week(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=4)

        assert local_dates(rule) == [
            date(2026, 9, 1),
            date(2026, 9, 3),
            date(2026, 9, 8),
            date(2026, 9, 10),
        ]

    # GIVEN weekdays that are out of order and repeated
    # WHEN the rule is made
    # THEN each weekday is there once, from Monday to Sunday
    def test_sorts_the_weekdays_and_drops_repeats(self, make_rule):
        rule = make_rule(weekdays=(Weekday.SU, Weekday.TH, Weekday.MO, Weekday.TH))

        assert rule.weekdays == (Weekday.MO, Weekday.TH, Weekday.SU)


class TestFirstDate:
    # GIVEN a date that is not a lesson day
    # WHEN a rule starts from it
    # THEN the first lesson is on the nearest later lesson day, whatever the interval is
    @pytest.mark.parametrize(
        ("first_date", "weekdays", "expected"),
        [
            (date(2026, 9, 4), (Weekday.MO,), date(2026, 9, 7)),
            (date(2026, 9, 2), (Weekday.MO, Weekday.FR), date(2026, 9, 4)),
            (date(2026, 9, 6), (Weekday.SA,), date(2026, 9, 12)),
        ],
    )
    @pytest.mark.parametrize("interval_weeks", [1, 2])
    def test_moves_to_the_nearest_lesson_day(
        self, make_rule, first_date, weekdays, expected, interval_weeks
    ):
        rule = make_rule(first_date=first_date, weekdays=weekdays, interval_weeks=interval_weeks)

        assert rule.first_date == expected
        assert local_dates(rule)[0] == expected

    # GIVEN a rule for every second week that starts on Wednesday and also has Monday
    # WHEN the lesson starts are computed
    # THEN the Monday of the first week is skipped and the interval counts from that week
    def test_counts_the_interval_from_the_week_of_the_first_lesson(self, make_rule):
        rule = make_rule(
            first_date=date(2026, 9, 2),
            weekdays=(Weekday.MO, Weekday.WE),
            interval_weeks=2,
            end=5,
        )

        assert local_dates(rule) == [
            date(2026, 9, 2),
            date(2026, 9, 14),
            date(2026, 9, 16),
            date(2026, 9, 28),
            date(2026, 9, 30),
        ]


class TestEnd:
    # GIVEN a number of lessons
    # WHEN the rule is made
    # THEN it ends on the date of the last lesson and has that many lessons
    def test_turns_a_number_of_lessons_into_the_last_date(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=3)

        assert rule.last_date == date(2026, 9, 8)
        assert len(rule.starts) == 3

    # GIVEN an end date that is not a lesson day
    # WHEN the rule is made
    # THEN the date is kept and the last lesson is before it
    def test_keeps_an_end_date_that_is_not_a_lesson_day(self, make_rule):
        rule = make_rule(end=date(2026, 9, 11))

        assert rule.last_date == date(2026, 9, 11)
        assert local_dates(rule) == [date(2026, 9, 1), date(2026, 9, 8)]

    # GIVEN a lesson late in the evening, in a timezone on either side of UTC
    # WHEN the rule ends on a lesson day
    # THEN that day has a lesson and the next one does not
    @pytest.mark.parametrize("timezone", [WARSAW, NEW_YORK])
    def test_includes_the_last_day(self, make_rule, timezone):
        rule = make_rule(
            weekdays=tuple(Weekday),
            start_time=time(23, 30),
            timezone=timezone,
            end=date(2026, 9, 3),
        )

        assert local_dates(rule) == [date(2026, 9, 1), date(2026, 9, 2), date(2026, 9, 3)]

    # GIVEN an end 52 weeks after the first lesson, as a date or as a number of lessons
    # WHEN the rule is made
    # THEN it is accepted and the last lesson is on that day
    @pytest.mark.parametrize("end", [date(2027, 8, 31), 53])
    def test_accepts_exactly_52_weeks(self, make_rule, end):
        rule = make_rule(end=end)

        assert rule.last_date == TUESDAY + timedelta(weeks=52)
        assert local_dates(rule)[-1] == TUESDAY + timedelta(weeks=52)

    # GIVEN an end more than 52 weeks after the first lesson
    # WHEN the rule is made
    # THEN it is refused as wrong input
    @pytest.mark.parametrize("end", [date(2027, 9, 1), 54, 10**12])
    def test_refuses_more_than_52_weeks(self, make_rule, end):
        with pytest.raises(InvalidInputError):
            make_rule(end=end)

    # GIVEN a first date that moves to a later lesson day
    # WHEN the end is 52 weeks after the lesson day, not after the given date
    # THEN it is accepted
    def test_counts_52_weeks_from_the_moved_first_date(self, make_rule):
        rule = make_rule(first_date=date(2026, 9, 2), end=date(2027, 9, 7))

        assert rule.first_date == date(2026, 9, 8)
        assert rule.last_date == date(2027, 9, 7)

    # GIVEN an end that leaves no lesson, also when it is after the given first date
    # WHEN the rule is made
    # THEN it is refused as wrong input
    @pytest.mark.parametrize(
        ("first_date", "end"),
        [
            (TUESDAY, date(2026, 8, 31)),
            (date(2026, 9, 2), date(2026, 9, 7)),
            (TUESDAY, 0),
            (TUESDAY, -1),
        ],
    )
    def test_refuses_an_end_before_the_first_lesson(self, make_rule, first_date, end):
        with pytest.raises(InvalidInputError):
            make_rule(first_date=first_date, end=end)


class TestStarts:
    # GIVEN a lesson at 18:00 in Warsaw every week
    # WHEN the clocks change between two lessons
    # THEN the local time stays and the UTC time moves by an hour
    @pytest.mark.parametrize(
        ("first_date", "expected"),
        [
            (
                date(2027, 3, 23),
                [
                    datetime(2027, 3, 23, 17, 0, tzinfo=UTC),
                    datetime(2027, 3, 30, 16, 0, tzinfo=UTC),
                ],
            ),
            (
                date(2026, 10, 20),
                [
                    datetime(2026, 10, 20, 16, 0, tzinfo=UTC),
                    datetime(2026, 10, 27, 17, 0, tzinfo=UTC),
                ],
            ),
        ],
    )
    def test_keeps_the_local_time_when_the_clocks_change(self, make_rule, first_date, expected):
        rule = make_rule(first_date=first_date, end=2)

        assert rule.starts == expected
        assert [start.utcoffset() for start in rule.starts] == [timedelta(0), timedelta(0)]
        assert [start.astimezone(WARSAW).time() for start in rule.starts] == [time(18, 0)] * 2

    # GIVEN an evening lesson in New York, which is already the next day in UTC
    # WHEN a rule is made for two lessons
    # THEN the weekday and the last date are the ones in New York
    def test_takes_the_dates_in_the_timezone_of_the_rule(self, make_rule):
        rule = make_rule(start_time=time(21, 0), timezone=NEW_YORK, end=2)

        assert rule.last_date == date(2026, 9, 8)
        assert rule.starts == [
            datetime(2026, 9, 2, 1, 0, tzinfo=UTC),
            datetime(2026, 9, 9, 1, 0, tzinfo=UTC),
        ]

    # GIVEN a first lesson at 02:30 on the night when clocks go from 02:00 to 03:00
    # WHEN the rule is made
    # THEN it is refused, because the stored start would come back as 03:30
    def test_refuses_a_first_lesson_at_a_time_that_does_not_exist(self, make_rule):
        with pytest.raises(InvalidInputError):
            make_rule(
                weekdays=(Weekday.SU,),
                start_time=time(2, 30),
                first_date=date(2027, 3, 28),
                end=date(2027, 4, 30),
            )


class TestStoredForm:
    # GIVEN a rule with two weekdays that ends in summer time
    # WHEN it is written as an RRULE
    # THEN the value ends at the last second of the last day in Warsaw, in UTC
    def test_writes_an_rfc_5545_value(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TH, Weekday.TU), end=date(2027, 6, 29))

        assert rule.rrule == "FREQ=WEEKLY;INTERVAL=1;BYDAY=TU,TH;UNTIL=20270629T215959Z"

    # GIVEN a rule for a Warsaw evening
    # WHEN its start is read
    # THEN it is the first lesson, in the timezone of the rule
    def test_starts_at_the_first_lesson_in_the_timezone_of_the_rule(self, make_rule):
        dtstart = make_rule(first_date=date(2026, 8, 29)).dtstart

        assert dtstart == datetime(2026, 9, 1, 16, 0, tzinfo=UTC)
        assert dtstart.tzinfo is WARSAW

    # GIVEN a rule stored as an RRULE and a start in UTC
    # WHEN it is parsed
    # THEN it is equal to the rule that was stored
    @pytest.mark.parametrize(
        "overrides",
        [
            {"weekdays": (Weekday.TU, Weekday.TH, Weekday.SU), "interval_weeks": 4, "end": 7},
            {"end": date(2026, 11, 13)},
            {"start_time": time(0, 15)},
            {"start_time": time(21, 45), "timezone": NEW_YORK},
        ],
    )
    def test_parses_back_to_the_same_rule(self, make_rule, overrides):
        rule = make_rule(**overrides)

        parsed = RecurrenceRule.parse(rule.rrule, rule.dtstart.astimezone(UTC), rule.timezone)

        assert parsed == rule


class TestLessons:
    # GIVEN a series with every field set
    # WHEN its lessons are made
    # THEN there is a scheduled lesson for each start, with the fields of the series
    def test_copies_the_fields_of_the_series(self, make_rule, tutor_id):
        shared = {
            "tutor_id": tutor_id,
            "workspace_id": WorkspaceId(uuid4()),
            "title": "Past simple",
            "description": "Bring the workbook",
            "meeting_url": "https://meet.google.com/abc-mnop-xyz",
            "duration_minutes": 90,
            "price": Money(amount=Decimal("150.00"), currency="PLN"),
        }
        series = LessonSeries(rule=make_rule(), **shared)

        lessons = series.lessons()

        assert [lesson.scheduled_start for lesson in lessons] == series.rule.starts
        assert len({lesson.id for lesson in lessons}) == 3
        for lesson in lessons:
            assert {name: getattr(lesson, name) for name in shared} == shared
            assert lesson.series_id == series.id
            assert lesson.is_series_exception is False
            assert lesson.status is LessonStatus.SCHEDULED

    # GIVEN a daily series of the longest lessons
    # WHEN the clocks go forward between two of them
    # THEN no lesson overlaps the next one
    def test_longest_daily_lessons_do_not_overlap_when_a_day_has_23_hours(
        self, make_rule, tutor_id
    ):
        rule = make_rule(weekdays=tuple(Weekday), first_date=date(2027, 3, 26), end=4)

        lessons = LessonSeries(tutor_id=tutor_id, rule=rule, duration_minutes=23 * 60).lessons()

        assert all(
            earlier.scheduled_end <= later.scheduled_start for earlier, later in pairwise(lessons)
        )

    # GIVEN a duration of one minute over 23 hours
    # WHEN a series is made with it
    # THEN it is refused, because on the day of 23 hours the lessons would overlap
    def test_refuses_a_lesson_longer_than_the_shortest_day(self, make_rule, tutor_id):
        with pytest.raises(ValidationError, match="duration_minutes"):
            LessonSeries(tutor_id=tutor_id, rule=make_rule(), duration_minutes=23 * 60 + 1)
