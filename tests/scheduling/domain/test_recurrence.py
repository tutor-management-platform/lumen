from datetime import UTC, date, datetime, time, timedelta

import pytest

from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.shared.errors import InvalidInputError

from .conftest import BEFORE_ALL, NEW_YORK, TUESDAY, WARSAW, local_dates, warsaw


def change_rule(rule: RecurrenceRule, now: datetime, **overrides) -> RecurrenceRule:
    unchanged = {
        "weekdays": rule.weekdays,
        "interval_weeks": rule.interval_weeks,
        "start_time": rule.start_time,
        "last_date": rule.last_date,
    }
    return rule.changed(now, **(unchanged | overrides))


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


class TestChanged:
    # GIVEN a rule for every Tuesday, at the start of a lesson or on the Wednesday after it
    # WHEN the weekdays or the interval change
    # THEN the new rule begins in the week of the next Tuesday, not in the week that had its lesson
    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({"weekdays": (Weekday.TH,)}, [17, 24]),
            ({"weekdays": (Weekday.TU, Weekday.TH)}, [15, 17, 22, 24, 29]),
            ({"interval_weeks": 2}, [15, 29]),
            ({"weekdays": (Weekday.TH, Weekday.MO), "interval_weeks": 2}, [14, 17, 28]),
        ],
    )
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 9, 12)])
    def test_begins_in_the_week_of_the_next_date(self, make_rule, overrides, expected, now):
        rule = make_rule(end=date(2026, 9, 30))

        changed = change_rule(rule, now, **overrides)

        assert local_dates(changed) == [date(2026, 9, day) for day in expected]
        assert changed.last_date == date(2026, 9, 30)

    # GIVEN a rule that starts in two months
    # WHEN it moves from Tuesday to Thursday
    # THEN it begins on the Thursday of its first week
    def test_begins_in_the_first_week_of_a_rule_that_has_not_started(self, make_rule):
        changed = change_rule(make_rule(), warsaw(7, 1), weekdays=(Weekday.TH,))

        assert local_dates(changed) == [date(2026, 9, 3), date(2026, 9, 10)]

    # GIVEN a rule for Tuesday and Thursday that will start on a Thursday
    # WHEN its time or its interval changes
    # THEN it still starts on that Thursday, without a lesson on the Tuesday before it
    @pytest.mark.parametrize(
        ("overrides", "expected"),
        [
            ({"start_time": time(19, 0)}, [3, 8, 10, 15, 17]),
            ({"interval_weeks": 2}, [3, 15, 17]),
        ],
    )
    def test_does_not_start_earlier_with_the_same_weekdays(self, make_rule, overrides, expected):
        rule = make_rule(
            weekdays=(Weekday.TU, Weekday.TH),
            first_date=date(2026, 9, 3),
            end=date(2026, 9, 17),
        )

        changed = change_rule(rule, BEFORE_ALL, **overrides)

        assert local_dates(changed) == [date(2026, 9, day) for day in expected]

    # GIVEN a rule for every Tuesday, on the Monday before a lesson
    # WHEN it moves to another weekday or to Monday at a time that is ahead or has passed
    # THEN it begins in this week if the new day is still ahead, otherwise in the next one
    @pytest.mark.parametrize(
        ("weekday", "hour", "first_day"),
        [
            (Weekday.TH, 18, 10),
            (Weekday.MO, 18, 7),
            (Weekday.MO, 12, 14),
            (Weekday.MO, 9, 14),
        ],
    )
    def test_begins_at_the_first_start_that_is_ahead(self, make_rule, weekday, hour, first_day):
        rule = make_rule(end=date(2026, 9, 30))

        changed = change_rule(rule, warsaw(9, 7, 12), weekdays=(weekday,), start_time=time(hour, 0))

        assert changed.starts[0] == warsaw(9, first_day, hour)

    # GIVEN a rule for Tuesday and Thursday at 18:00, on a Tuesday at 18:00 or at 19:00
    # WHEN the time changes to 20:00
    # THEN the new rule begins on Thursday, without a second lesson on this Tuesday
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 8, 19)])
    def test_does_not_repeat_a_day_that_had_its_lesson(self, make_rule, now):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=date(2026, 9, 15))

        changed = change_rule(rule, now, start_time=time(20, 0))

        assert changed.starts == [warsaw(9, 10, 20), warsaw(9, 15, 20)]

    # GIVEN a rule with an interval from 1 to 4 weeks, in the week after its first lesson
    # WHEN the interval stays while the time changes, or the interval itself changes
    # THEN the week of the next date has lessons and the new interval counts from it
    @pytest.mark.parametrize(
        ("old", "new", "expected"),
        [
            (1, 1, [date(2026, 9, 15), date(2026, 9, 22)]),
            (2, 2, [date(2026, 9, 15), date(2026, 9, 29)]),
            (3, 3, [date(2026, 9, 22), date(2026, 10, 13)]),
            (4, 4, [date(2026, 9, 29), date(2026, 10, 27)]),
            (1, 4, [date(2026, 9, 15), date(2026, 10, 13)]),
            (2, 1, [date(2026, 9, 15), date(2026, 9, 22)]),
            (4, 3, [date(2026, 9, 29), date(2026, 10, 20)]),
        ],
    )
    def test_counts_the_interval_from_the_week_of_the_next_date(
        self, make_rule, old, new, expected
    ):
        rule = make_rule(interval_weeks=old, end=date(2026, 12, 31))

        changed = change_rule(rule, warsaw(9, 9), interval_weeks=new, start_time=time(9, 0))

        assert local_dates(changed)[:2] == expected

    # GIVEN a rule for Tuesday and Thursday, on a Tuesday after the lesson
    # WHEN it changes to every third Monday
    # THEN it begins three weeks after the Monday of this week, which has passed
    def test_skips_to_the_next_week_of_the_interval(self, make_rule):
        rule = make_rule(weekdays=(Weekday.TU, Weekday.TH), end=date(2026, 10, 31))

        changed = change_rule(rule, warsaw(9, 8, 19), weekdays=(Weekday.MO,), interval_weeks=3)

        assert local_dates(changed) == [date(2026, 9, 28), date(2026, 10, 19)]

    # GIVEN a rule for every second Tuesday that ended on September 15
    # WHEN it gets a later end and another weekday a week after that
    # THEN it begins in the week of September 29, the next date it would have without an end
    def test_continues_a_finished_rule(self, make_rule):
        rule = make_rule(interval_weeks=2, end=2)

        changed = change_rule(
            rule, warsaw(9, 22), weekdays=(Weekday.MO,), last_date=date(2026, 10, 12)
        )

        assert local_dates(changed) == [date(2026, 9, 28), date(2026, 10, 12)]

    # GIVEN a rule for Sunday evenings in New York, which are Mondays in UTC
    # WHEN it moves to Monday before the first lesson
    # THEN it begins on the Monday of the same week in New York
    def test_takes_the_week_in_the_timezone_of_the_rule(self, make_rule):
        rule = make_rule(
            weekdays=(Weekday.SU,),
            first_date=date(2026, 9, 6),
            start_time=time(21, 0),
            timezone=NEW_YORK,
        )

        changed = change_rule(rule, BEFORE_ALL, weekdays=(Weekday.MO,))

        assert changed.first_date == date(2026, 8, 31)
        assert changed.starts[0] == datetime(2026, 9, 1, 1, 0, tzinfo=UTC)

    # GIVEN a rule in summer time
    # WHEN the time changes to 19:00 in the week before the clocks go back
    # THEN the new rule has 19:00 of the local time
    def test_keeps_the_local_time_after_a_clock_change(self, make_rule):
        rule = make_rule(first_date=date(2026, 10, 13), end=3)

        changed = change_rule(rule, warsaw(10, 14), start_time=time(19, 0))

        assert changed.starts == [
            datetime(2026, 10, 20, 17, 0, tzinfo=UTC),
            datetime(2026, 10, 27, 18, 0, tzinfo=UTC),
        ]

    # GIVEN a rule of exactly 52 weeks that has not started
    # WHEN it moves from Tuesday to Monday with the same end
    # THEN the end moves too, to 52 weeks after the new first date
    def test_caps_an_end_that_does_not_change(self, make_rule):
        changed = change_rule(make_rule(end=53), BEFORE_ALL, weekdays=(Weekday.MO,))

        assert changed.first_date == date(2026, 8, 31)
        assert changed.last_date == date(2026, 8, 31) + timedelta(weeks=52)

    # GIVEN a rule for every Tuesday, on the Wednesday before September 15
    # WHEN the end changes to 52 weeks after the new first date or to one day more
    # THEN only the first one is accepted
    def test_refuses_a_changed_end_after_52_weeks(self, make_rule):
        rule, now = make_rule(), warsaw(9, 9)
        latest = date(2026, 9, 15) + timedelta(weeks=52)

        assert change_rule(rule, now, last_date=latest).last_date == latest
        with pytest.raises(InvalidInputError):
            change_rule(rule, now, last_date=latest + timedelta(days=1))

    # GIVEN a rule that ends on Tuesday, September 15
    # WHEN it moves to Thursday with the same end
    # THEN it is refused, because the first Thursday is after the end
    def test_refuses_when_no_date_is_left(self, make_rule):
        with pytest.raises(InvalidInputError):
            change_rule(make_rule(end=3), warsaw(9, 9), weekdays=(Weekday.TH,))

    # GIVEN a rule for Sundays, a week before the clocks go from 02:00 to 03:00
    # WHEN the time changes to 02:30
    # THEN it is refused, because the first new lesson would be at a time that does not exist
    def test_refuses_to_begin_at_a_time_that_does_not_exist(self, make_rule):
        rule = make_rule(weekdays=(Weekday.SU,), first_date=date(2027, 3, 21))

        with pytest.raises(InvalidInputError):
            change_rule(rule, warsaw(3, 22, year=2027), start_time=time(2, 30))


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
