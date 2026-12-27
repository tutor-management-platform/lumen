from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import pairwise
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.series import LessonSeries, RecurrenceRule, SeriesChange, Weekday
from lumen.shared.domain.ids import LessonId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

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


@pytest.fixture
def make_series(make_rule, tutor_id):
    def build(duration_minutes=60, **rule) -> tuple[LessonSeries, list[Lesson]]:
        series = LessonSeries(
            tutor_id=tutor_id,
            title="Past simple",
            rule=make_rule(**({"end": 4} | rule)),
            duration_minutes=duration_minutes,
        )
        return series, series.lessons()

    return build


def local_dates(rule: RecurrenceRule) -> list[date]:
    return [start.astimezone(rule.timezone).date() for start in rule.starts]


def warsaw(month: int, day: int, hour: int = 18, minute: int = 0, year: int = 2026) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=WARSAW)


def change(
    series: LessonSeries,
    lesson: Lesson,
    lessons: list[Lesson],
    now: datetime = BEFORE_ALL,
    **overrides,
) -> SeriesChange:
    unchanged = {
        "scheduled_start": lesson.scheduled_start,
        "workspace_id": series.workspace_id,
        "title": series.title,
        "description": series.description,
        "meeting_url": series.meeting_url,
        "duration_minutes": series.duration_minutes,
        "price": series.price,
    }
    return series.change_following(lesson, lessons, now, **(unchanged | overrides))


def starts(lessons: list[Lesson]) -> list[datetime]:
    return [lesson.scheduled_start for lesson in lessons]


def ids(lessons: list[Lesson]) -> list[LessonId]:
    return [lesson.id for lesson in lessons]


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


class TestBefore:
    # GIVEN a rule with lessons on Tuesday and Thursday
    # WHEN it is cut at the start of the second Thursday
    # THEN it ends on the Tuesday before and nothing else changes
    def test_ends_on_the_last_date_before_the_moment(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=6)

        cut = rule.before(warsaw(9, 10))

        assert cut == rule.model_copy(update={"last_date": date(2026, 9, 8)})

    # GIVEN a rule for an evening in New York, which is already the next day in UTC
    # WHEN it is cut at the start of its third lesson
    # THEN the last date is the one in New York
    def test_takes_the_last_date_in_the_timezone_of_the_rule(self, make_rule):
        rule = make_rule(start_time=time(21, 0), timezone=NEW_YORK)

        assert rule.before(rule.starts[2]).last_date == date(2026, 9, 8)

    # GIVEN a rule
    # WHEN it is cut at its first lesson
    # THEN it ends on its first date
    def test_ends_on_the_first_date_when_no_start_is_before(self, make_rule):
        assert make_rule().before(warsaw(9, 1)).last_date == TUESDAY


class TestSince:
    # GIVEN a rule for Tuesday and Thursday of every second week
    # WHEN it is cut at a Thursday
    # THEN it begins on that Thursday and keeps the same weeks and the same end
    def test_keeps_the_weeks_of_the_interval(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), interval_weeks=2, end=date(2026, 10, 9))

        later = rule.since(warsaw(9, 17))

        assert later.first_date == date(2026, 9, 17)
        assert later.last_date == date(2026, 10, 9)
        assert later.starts == rule.starts[3:]

    # GIVEN a rule with a lesson every Tuesday
    # WHEN it is cut right after a lesson starts
    # THEN it begins at the next lesson
    def test_begins_at_the_first_start_after_a_moment_between_lessons(self, make_rule):
        rule = make_rule()

        assert rule.since(warsaw(9, 8, 18, 1)).starts == rule.starts[2:]

    # GIVEN a rule in summer time
    # WHEN it is cut after the clocks go back
    # THEN the local time of the lessons stays
    def test_keeps_the_local_time_after_a_clock_change(self, make_rule):
        rule = make_rule(first_date=date(2026, 10, 20), end=3)

        later = rule.since(warsaw(10, 27))

        assert later.start_time == time(18, 0)
        assert later.starts == [
            datetime(2026, 10, 27, 17, 0, tzinfo=UTC),
            datetime(2026, 11, 3, 17, 0, tzinfo=UTC),
        ]

    # GIVEN a rule for 02:30 on Sundays
    # WHEN it is cut at the night when clocks go from 02:00 to 03:00
    # THEN it is refused, because the stored rule would come back as 03:30
    def test_refuses_to_begin_at_a_time_that_does_not_exist(self, make_rule):
        rule = make_rule(
            weekdays=(Weekday.SU,), start_time=time(2, 30), first_date=date(2027, 3, 21)
        )

        with pytest.raises(InvalidInputError):
            rule.since(rule.starts[1])


class TestMoved:
    # GIVEN a rule for Tuesday and Thursday of every second week
    # WHEN a Thursday lesson gets another time on the same day
    # THEN the rule begins on that day at the new time and keeps the days and the weeks
    def test_changes_the_time(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), interval_weeks=2, end=6)

        moved = rule.moved(warsaw(9, 3), warsaw(9, 3, 9, 15))

        assert moved.start_time == time(9, 15)
        assert moved.weekdays == rule.weekdays
        assert moved.last_date == rule.last_date
        assert local_dates(moved) == local_dates(rule)[1:]

    # GIVEN a rule for Tuesday and Thursday
    # WHEN a Tuesday lesson moves to Wednesday or to Friday
    # THEN the new weekday takes the place of Tuesday, and the Thursday of that week stays
    @pytest.mark.parametrize(
        ("new_day", "weekdays", "expected"),
        [
            (2, (Weekday.WE, Weekday.TH), [2, 3, 9, 10]),
            (4, (Weekday.TH, Weekday.FR), [3, 4, 10]),
        ],
    )
    def test_replaces_the_weekday(self, make_rule, new_day, weekdays, expected):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=date(2026, 9, 10))

        moved = rule.moved(warsaw(9, 1), warsaw(9, new_day))

        assert moved.weekdays == weekdays
        assert local_dates(moved) == [date(2026, 9, day) for day in expected]

    # GIVEN a rule for every second Tuesday
    # WHEN a lesson moves to the Tuesday in between
    # THEN the series goes on in the other weeks
    def test_moves_the_weeks_of_the_interval(self, make_rule):
        rule = make_rule(interval_weeks=2, end=date(2026, 10, 6))

        moved = rule.moved(warsaw(9, 1), warsaw(9, 8))

        assert local_dates(moved) == [date(2026, 9, 8), date(2026, 9, 22), date(2026, 10, 6)]

    # GIVEN a rule for a Tuesday evening in New York, which is Wednesday in UTC
    # WHEN the lesson moves two hours earlier, to Tuesday in UTC as well
    # THEN the weekday and the dates stay
    def test_compares_the_days_in_the_timezone_of_the_rule(self, make_rule):
        rule = make_rule(start_time=time(21, 0), timezone=NEW_YORK)

        moved = rule.moved(rule.starts[0], rule.starts[0] - timedelta(hours=2))

        assert moved.weekdays == (Weekday.TU,)
        assert moved.start_time == time(19, 0)
        assert local_dates(moved) == local_dates(rule)

    # GIVEN a rule for 18:00 in Warsaw in summer time
    # WHEN a lesson moves to 19:00 on a date after the clocks go back
    # THEN the rule has 19:00 of the local time
    def test_takes_the_local_time_after_a_clock_change(self, make_rule):
        rule = make_rule(first_date=date(2026, 10, 20))

        moved = rule.moved(rule.starts[0], datetime(2026, 10, 27, 18, 0, tzinfo=UTC))

        assert moved.start_time == time(19, 0)
        assert moved.starts[0] == datetime(2026, 10, 27, 18, 0, tzinfo=UTC)

    # GIVEN a series of exactly 52 weeks
    # WHEN its first lesson moves one day earlier
    # THEN the end moves too, to 52 weeks after the new first date
    def test_ends_52_weeks_after_the_new_first_date_at_the_latest(self, make_rule):
        rule = make_rule(end=TUESDAY + timedelta(weeks=52))

        moved = rule.moved(warsaw(9, 1), warsaw(8, 31))

        assert moved.first_date == date(2026, 8, 31)
        assert moved.last_date == date(2026, 8, 31) + timedelta(weeks=52)

    # GIVEN a rule for Tuesday and Thursday
    # WHEN a Tuesday lesson moves to a Thursday
    # THEN it is refused, because the series already has that weekday
    @pytest.mark.parametrize("new_day", [3, 10])
    def test_refuses_a_weekday_the_series_has(self, make_rule, new_day):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=6)

        with pytest.raises(InvalidInputError, match="TH"):
            rule.moved(warsaw(9, 1), warsaw(9, new_day))

    # GIVEN a rule that ends on September 15
    # WHEN a lesson moves to a later date
    # THEN it is refused
    def test_refuses_a_date_after_the_end(self, make_rule):
        with pytest.raises(InvalidInputError):
            make_rule(end=3).moved(warsaw(9, 1), warsaw(9, 16))

    # GIVEN a rule for Sundays
    # WHEN a lesson moves to a skipped time, to a repeated one or to one with seconds
    # THEN it is refused, because the rule cannot store that start
    @pytest.mark.parametrize(
        ("first_date", "new_start"),
        [
            (date(2027, 3, 21), warsaw(3, 28, 2, 30, year=2027)),
            (date(2026, 10, 18), datetime(2026, 10, 25, 1, 30, tzinfo=UTC)),
            (date(2026, 9, 6), datetime(2026, 9, 6, 9, 0, 30, tzinfo=UTC)),
            (date(2026, 9, 6), datetime(2026, 9, 6, 9, 0, 0, 1, tzinfo=UTC)),
        ],
        ids=["skipped", "repeated", "seconds", "microseconds"],
    )
    def test_refuses_a_start_the_rule_cannot_store(self, make_rule, first_date, new_start):
        rule = make_rule(weekdays=(Weekday.SU,), first_date=first_date)

        with pytest.raises(InvalidInputError):
            rule.moved(rule.starts[0], new_start)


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


class TestChangeFollowingWithoutAMove:
    # GIVEN a series in which no lesson has started
    # WHEN every field but the start is changed from the first lesson
    # THEN the series and all its lessons have the new values, without a split
    def test_changes_every_field_in_place(self, make_series):
        series, lessons = make_series()
        rule, old_ids, old_starts = series.rule, ids(lessons), starts(lessons)
        fields = {
            "workspace_id": WorkspaceId(uuid4()),
            "title": "Present perfect",
            "description": "Bring the workbook",
            "meeting_url": "https://meet.google.com/abc-mnop-xyz",
            "duration_minutes": 90,
            "price": Money(amount=Decimal("150.00"), currency="PLN"),
        }

        result = change(series, lessons[0], lessons, **fields)

        assert result.earlier_series is None
        assert result.earlier_lesson_ids == result.deleted_lesson_ids == []
        assert ids(result.updated_lessons) == old_ids
        assert starts(result.updated_lessons) == old_starts
        assert series.rule == rule
        for changed in [series, *result.updated_lessons]:
            assert {name: getattr(changed, name) for name in fields} == fields

    # GIVEN a series that was changed long ago, with a lesson that the tutor completed by hand
    # WHEN the title is changed
    # THEN the lesson keeps its status and creation time, and the time of the last change is new
    def test_keeps_the_status_and_the_creation_time(self, make_series):
        series, lessons = make_series()
        lessons[0].change_status(LessonStatus.COMPLETED)
        created_at = lessons[0].created_at
        before = series.updated_at = BEFORE_ALL - timedelta(days=365)

        result = change(series, lessons[0], lessons, title="Present perfect")

        assert result.updated_lessons[0].status is LessonStatus.COMPLETED
        assert result.updated_lessons[0].created_at == created_at
        assert series.updated_at > before

    # GIVEN a series in which no lesson has started
    # WHEN the title is changed from the third lesson
    # THEN the first two lessons go to a new series and the changed part keeps the old id
    def test_splits_when_an_earlier_lesson_has_not_started(self, make_series):
        series, lessons = make_series()
        series_id, rule = series.id, series.rule

        result = change(series, lessons[2], lessons, title="Present perfect")

        assert result.earlier_series.id != series_id
        assert result.earlier_series.title == "Past simple"
        assert result.earlier_series.rule == rule.before(warsaw(9, 15))
        assert result.earlier_lesson_ids == ids(lessons[:2])
        assert [lesson.title for lesson in lessons[:2]] == ["Past simple"] * 2
        assert series.id == series_id
        assert series.title == "Present perfect"
        assert series.rule == rule.since(warsaw(9, 15))
        assert ids(result.updated_lessons) == ids(lessons[2:])
        assert result.deleted_lesson_ids == []

    # GIVEN a series in which all lessons before the third one have started
    # WHEN the title or the duration is changed from the third lesson
    # THEN only the change of the duration splits the series
    @pytest.mark.parametrize(
        ("overrides", "splits"),
        [({"title": "Present perfect"}, False), ({"duration_minutes": 90}, True)],
    )
    def test_splits_started_lessons_off_only_when_the_duration_changes(
        self, make_series, overrides, splits
    ):
        series, lessons = make_series()
        rule = series.rule

        result = change(series, lessons[2], lessons, now=warsaw(9, 9), **overrides)

        assert (result.earlier_series is not None) is splits
        assert result.deleted_lesson_ids == []
        assert result.earlier_lesson_ids == (ids(lessons[:2]) if splits else [])
        assert series.rule == (rule.since(warsaw(9, 15)) if splits else rule)
        assert ids(result.updated_lessons) == ids(lessons[2:])

    # GIVEN a series in which the only earlier lesson is an exception that has not started
    # WHEN the duration is changed from the second lesson
    # THEN the series is not split and the exception stays as it is
    def test_does_not_split_exceptions_off(self, make_series):
        series, lessons = make_series()
        lessons[0].mark_as_series_exception()

        result = change(series, lessons[1], lessons, duration_minutes=90)

        assert result.earlier_series is None
        assert result.earlier_lesson_ids == result.deleted_lesson_ids == []
        assert ids(result.updated_lessons) == ids(lessons[1:])
        assert lessons[0].duration_minutes == 60

    # GIVEN a series with an exception before the cut and one after it
    # WHEN the title is changed from the third lesson
    # THEN the earlier exception goes to the earlier part and the later one is left alone
    def test_leaves_exceptions_in_their_part(self, make_series):
        series, lessons = make_series()
        lessons[1].mark_as_series_exception()
        lessons[3].mark_as_series_exception()

        result = change(series, lessons[2], lessons, title="Present perfect")

        assert result.earlier_lesson_ids == ids(lessons[:2])
        assert ids(result.updated_lessons) == [lessons[2].id]
        assert result.deleted_lesson_ids == []
        assert lessons[3].title == "Past simple"

    # GIVEN a series whose second lesson has started, at this moment or an hour ago
    # WHEN the title is changed from that lesson
    # THEN only the lessons after it are changed
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 8, 19)])
    def test_leaves_a_started_lesson_alone(self, make_series, now):
        series, lessons = make_series()

        result = change(series, lessons[1], lessons, now=now, title="Present perfect")

        assert result.earlier_series is None
        assert ids(result.updated_lessons) == ids(lessons[2:])
        assert lessons[1].title == "Past simple"

    # GIVEN a series whose second lesson has started
    # WHEN the duration is changed from that lesson
    # THEN the started lesson goes to the earlier part
    def test_splits_after_a_started_lesson(self, make_series):
        series, lessons = make_series()

        result = change(series, lessons[1], lessons, now=warsaw(9, 8), duration_minutes=90)

        assert result.earlier_lesson_ids == ids(lessons[:2])
        assert result.earlier_series.rule.last_date == date(2026, 9, 8)
        assert series.rule.first_date == date(2026, 9, 15)
        assert lessons[1].duration_minutes == 60

    # GIVEN a lesson of the series that was moved by hand past the third lesson
    # WHEN the title is changed from it
    # THEN the lessons after its real start are changed, and the lesson itself is not among them
    def test_starts_from_the_real_start_of_an_exception(self, make_series):
        series, lessons = make_series()
        moved = lessons[0]
        moved.scheduled_start = warsaw(9, 16)
        moved.mark_as_series_exception()

        result = change(series, moved, lessons, title="Present perfect")

        assert result.earlier_lesson_ids == ids(lessons[1:3])
        assert ids(result.updated_lessons) == [lessons[3].id]
        assert moved.title == "Past simple"

    # GIVEN an exception with no regular lessons after it
    # WHEN the lessons are changed from it
    # THEN the change is empty and the series stays as it is, also with a duration that is too long
    def test_changes_nothing_after_the_last_exception(self, make_series):
        series, lessons = make_series()
        lessons[3].mark_as_series_exception()
        before = series.model_copy()

        result = change(
            series, lessons[3], lessons, title="Present perfect", duration_minutes=23 * 60 + 1
        )

        assert result == SeriesChange(None, [], [], [])
        assert series == before

    # GIVEN a series whose last lesson has started, a regular one or an exception
    # WHEN the lessons are changed from it
    # THEN it is refused, because nothing is left to change
    @pytest.mark.parametrize("is_exception", [False, True])
    def test_refuses_when_nothing_is_left(self, make_series, is_exception):
        series, lessons = make_series()
        lessons[3].is_series_exception = is_exception

        with pytest.raises(InvalidInputError):
            change(series, lessons[3], lessons, now=warsaw(9, 22), title="Present perfect")

    # GIVEN a series
    # WHEN the duration gets one minute longer than 23 hours
    # THEN it is refused as wrong input
    def test_refuses_a_duration_over_23_hours(self, make_series):
        series, lessons = make_series()

        with pytest.raises(InvalidInputError):
            change(series, lessons[0], lessons, duration_minutes=23 * 60 + 1)


class TestChangeFollowingWithAMove:
    # GIVEN a series across the night when the clocks go back
    # WHEN the first lesson moves from 18:00 to 19:00
    # THEN every lesson keeps its row and starts at 19:00 of the local time
    def test_moves_the_time_of_every_lesson(self, make_series):
        series, lessons = make_series(first_date=date(2026, 10, 20), end=2)
        old_ids = ids(lessons)

        result = change(series, lessons[0], lessons, scheduled_start=warsaw(10, 20, 19))

        assert result.earlier_series is None
        assert result.deleted_lesson_ids == []
        assert {lesson.id: lesson.scheduled_start for lesson in result.updated_lessons} == dict(
            zip(
                old_ids,
                [
                    datetime(2026, 10, 20, 17, 0, tzinfo=UTC),
                    datetime(2026, 10, 27, 18, 0, tzinfo=UTC),
                ],
                strict=True,
            )
        )
        assert series.rule.start_time == time(19, 0)

    # GIVEN a series whose first lesson has started
    # WHEN the second lesson moves to another time
    # THEN the started lesson goes to the earlier part with the old time
    def test_splits_started_lessons_off(self, make_series):
        series, lessons = make_series()

        result = change(
            series, lessons[1], lessons, now=warsaw(9, 2), scheduled_start=warsaw(9, 8, 9)
        )

        assert result.earlier_series.rule.start_time == time(18, 0)
        assert local_dates(result.earlier_series.rule) == [TUESDAY]
        assert result.earlier_lesson_ids == [lessons[0].id]
        assert starts(result.updated_lessons) == [
            warsaw(9, 8, 9),
            warsaw(9, 15, 9),
            warsaw(9, 22, 9),
        ]

    # GIVEN a series for Tuesday and Thursday
    # WHEN a Tuesday lesson moves to another day of the week, before Thursday or after it
    # THEN the Tuesdays move by the same number of days, the Thursdays stay, all keep their rows
    @pytest.mark.parametrize("new_day", [2, 4])
    def test_moves_the_lessons_of_one_weekday(self, make_series, new_day):
        series, lessons = make_series(weekdays=(Weekday.TU, Weekday.TH), end=date(2026, 9, 11))

        result = change(
            series,
            lessons[0],
            lessons,
            scheduled_start=warsaw(9, new_day, 10),
            title="Present perfect",
        )

        assert result.earlier_series is None
        assert result.deleted_lesson_ids == []
        assert ids(result.updated_lessons) == ids(lessons)
        assert starts(result.updated_lessons) == [
            warsaw(9, new_day, 10),
            warsaw(9, 3, 10),
            warsaw(9, new_day + 7, 10),
            warsaw(9, 10, 10),
        ]
        assert {lesson.title for lesson in result.updated_lessons} == {"Present perfect"}
        assert set(starts(lessons)) == set(series.rule.starts)

    # GIVEN a series for Tuesday and Thursday of every second week
    # WHEN a Tuesday lesson moves to the Wednesday of the next week
    # THEN the Thursdays move by a week too, because the series has no lessons in the old weeks
    def test_moves_every_weekday_to_the_other_weeks(self, make_series):
        series, lessons = make_series(
            weekdays=(Weekday.TU, Weekday.TH), interval_weeks=2, end=date(2026, 9, 24)
        )

        result = change(series, lessons[0], lessons, scheduled_start=warsaw(9, 9))

        assert ids(result.updated_lessons) == ids(lessons)
        assert starts(lessons) == [warsaw(9, 9), warsaw(9, 10), warsaw(9, 23), warsaw(9, 24)]
        assert series.rule.starts == starts(lessons)

    # GIVEN a weekly series that ends on its last Tuesday
    # WHEN the first lesson moves to a later day
    # THEN every lesson moves by the same number of days, and the one after the end is deleted
    @pytest.mark.parametrize("days", [1, 7])
    def test_deletes_a_lesson_that_moves_past_the_end(self, make_series, days):
        series, lessons = make_series()
        old_starts = starts(lessons)

        result = change(series, lessons[0], lessons, scheduled_start=warsaw(9, 1 + days))

        assert ids(result.updated_lessons) == ids(lessons[:3])
        assert starts(result.updated_lessons) == [
            start + timedelta(days=days) for start in old_starts[:3]
        ]
        assert result.deleted_lesson_ids == [lessons[3].id]
        assert series.rule.last_date == date(2026, 9, 22)

    # GIVEN an evening series in New York, where a lesson is already the next day in UTC
    # WHEN the first lesson moves two hours earlier, to the same day in UTC
    # THEN all lessons keep their rows
    def test_matches_the_days_in_the_timezone_of_the_series(self, make_series):
        series, lessons = make_series(start_time=time(21, 0), timezone=NEW_YORK)
        old_starts = starts(lessons)

        result = change(
            series, lessons[0], lessons, scheduled_start=old_starts[0] - timedelta(hours=2)
        )

        assert starts(result.updated_lessons) == [
            start - timedelta(hours=2) for start in old_starts
        ]
        assert result.deleted_lesson_ids == []

    # GIVEN a series with a date deleted by hand and a date whose lesson is an exception
    # WHEN the first lesson moves to another time
    # THEN these dates do not get a lesson
    def test_does_not_bring_back_a_date_without_a_regular_lesson(self, make_series):
        series, lessons = make_series()
        lessons[2].mark_as_series_exception()
        left = [lessons[0], lessons[2], lessons[3]]

        result = change(series, lessons[0], left, scheduled_start=warsaw(9, 1, 9))

        assert starts(result.updated_lessons) == [warsaw(9, 1, 9), warsaw(9, 22, 9)]
        assert result.deleted_lesson_ids == []
        assert lessons[2].scheduled_start == warsaw(9, 15)

    # GIVEN a series with its second and third dates deleted by hand
    # WHEN the first lesson moves to the second date
    # THEN it keeps its row there, the third date stays free, and the last lesson is past the end
    def test_moves_to_a_date_that_was_deleted(self, make_series):
        series, lessons = make_series()

        result = change(series, lessons[0], [lessons[0], lessons[3]], scheduled_start=warsaw(9, 8))

        assert ids(result.updated_lessons) == [lessons[0].id]
        assert starts(result.updated_lessons) == [warsaw(9, 8)]
        assert result.deleted_lesson_ids == [lessons[3].id]

    # GIVEN a series whose first date was deleted by hand
    # WHEN the second lesson moves back to that date
    # THEN all lessons move a week earlier
    def test_moves_back_to_a_free_date(self, make_series):
        series, lessons = make_series()

        result = change(series, lessons[1], lessons[1:], scheduled_start=warsaw(9, 1))

        assert ids(result.updated_lessons) == ids(lessons[1:])
        assert starts(result.updated_lessons) == [warsaw(9, 1), warsaw(9, 8), warsaw(9, 15)]
        assert result.deleted_lesson_ids == []

    # GIVEN a series of exactly 52 weeks
    # WHEN the first lesson moves one day earlier
    # THEN every lesson moves to Monday
    def test_moves_a_series_of_52_weeks_one_day_earlier(self, make_series):
        series, lessons = make_series(end=53)

        result = change(
            series,
            lessons[0],
            lessons,
            now=datetime(2026, 8, 1, tzinfo=UTC),
            scheduled_start=warsaw(8, 31),
        )

        assert ids(result.updated_lessons) == ids(lessons)
        assert starts(result.updated_lessons) == series.rule.starts
        assert result.deleted_lesson_ids == []

    # GIVEN a series with an earlier lesson on September 8
    # WHEN the third lesson moves to September 8 or before it
    # THEN it is refused and the series stays as it is
    @pytest.mark.parametrize("new_day", [7, 8])
    def test_refuses_a_date_not_after_the_earlier_part(self, make_series, new_day):
        series, lessons = make_series()
        before = series.model_copy()

        with pytest.raises(InvalidInputError):
            change(series, lessons[2], lessons, scheduled_start=warsaw(9, new_day, 20))

        assert series == before
        assert starts(lessons) == series.rule.starts

    # GIVEN a series in which no lesson has started
    # WHEN the first lesson moves to this moment
    # THEN it is refused
    def test_refuses_a_start_that_is_not_in_the_future(self, make_series):
        series, lessons = make_series()

        with pytest.raises(InvalidInputError):
            change(
                series,
                lessons[0],
                lessons,
                now=warsaw(9, 1, 10),
                scheduled_start=warsaw(9, 1, 10),
            )

    # GIVEN a lesson that starts at this moment or started an hour ago
    # WHEN it moves to the next week
    # THEN it is refused, because started lessons do not change
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 8, 19)])
    def test_refuses_to_move_a_started_lesson(self, make_series, now):
        series, lessons = make_series()

        with pytest.raises(InvalidInputError):
            change(series, lessons[1], lessons, now=now, scheduled_start=warsaw(9, 15))

    # GIVEN an exception, with regular lessons after it or without them
    # WHEN it moves together with the following lessons
    # THEN it is refused
    @pytest.mark.parametrize("position", [1, 3])
    def test_refuses_to_move_an_exception(self, make_series, position):
        series, lessons = make_series()
        lessons[position].mark_as_series_exception()

        with pytest.raises(InvalidInputError):
            change(
                series,
                lessons[position],
                lessons,
                scheduled_start=lessons[position].scheduled_start + timedelta(hours=1),
            )


class TestCutFollowing:
    # GIVEN a series with an exception and a cancelled lesson after the second lesson
    # WHEN it is cut at the second lesson
    # THEN this lesson and all after it are deleted and the rule ends on the first date
    def test_deletes_every_following_lesson(self, make_series):
        series, lessons = make_series()
        lessons[2].mark_as_series_exception()
        lessons[3].change_status(LessonStatus.CANCELLED)
        series_id = series.id
        before = series.updated_at = BEFORE_ALL - timedelta(days=365)

        deleted = series.cut_following(lessons[1], lessons, BEFORE_ALL)

        assert deleted == ids(lessons[1:])
        assert series.id == series_id
        assert local_dates(series.rule) == [TUESDAY]
        assert series.updated_at > before

    # GIVEN a series whose second lesson has started, at this moment or an hour ago
    # WHEN it is cut at that lesson
    # THEN the started lesson and its date stay
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 8, 19)])
    def test_keeps_a_started_lesson(self, make_series, now):
        series, lessons = make_series()

        deleted = series.cut_following(lessons[1], lessons, now)

        assert deleted == ids(lessons[2:])
        assert series.rule.last_date == date(2026, 9, 8)

    # GIVEN a started series whose only lesson ahead is an exception
    # WHEN it is cut at the first lesson
    # THEN the exception is deleted
    def test_deletes_a_lone_exception(self, make_series):
        series, lessons = make_series()
        lessons[3].mark_as_series_exception()

        deleted = series.cut_following(lessons[0], lessons, warsaw(9, 16))

        assert deleted == [lessons[3].id]

    # GIVEN a series in which no lesson has started
    # WHEN it is cut at the first lesson
    # THEN all lessons are deleted and the rule ends on its first date
    def test_ends_on_the_first_date_when_nothing_is_before_the_cut(self, make_series):
        series, lessons = make_series()

        deleted = series.cut_following(lessons[0], lessons, BEFORE_ALL)

        assert deleted == ids(lessons)
        assert series.rule.last_date == series.rule.first_date == TUESDAY

    # GIVEN a series whose last lesson has started
    # WHEN it is cut at that lesson
    # THEN it is refused and the rule stays
    def test_refuses_when_nothing_is_left(self, make_series):
        series, lessons = make_series()
        rule = series.rule

        with pytest.raises(InvalidInputError):
            series.cut_following(lessons[3], lessons, warsaw(9, 22))

        assert series.rule == rule
