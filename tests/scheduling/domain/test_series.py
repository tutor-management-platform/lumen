from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from itertools import pairwise
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.recurrence import Weekday
from lumen.scheduling.domain.series import LessonSeries, LessonTemplate, SeriesChange
from lumen.shared.domain.ids import LessonId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError

from .conftest import BEFORE_ALL, NEW_YORK, TUESDAY, local_dates, warsaw


@pytest.fixture
def make_series(make_rule, tutor_id):
    def build(duration_minutes=60, **rule) -> tuple[LessonSeries, list[Lesson]]:
        series = LessonSeries(
            tutor_id=tutor_id,
            rule=make_rule(**({"end": 4} | rule)),
            template=LessonTemplate(title="Past simple", duration_minutes=duration_minutes),
        )
        return series, series.lessons()

    return build


def change(
    series: LessonSeries,
    lesson: Lesson,
    lessons: list[Lesson],
    now: datetime = BEFORE_ALL,
    scheduled_start: datetime | None = None,
    **template,
) -> SeriesChange:
    return series.change_following(
        lesson,
        lessons,
        now,
        scheduled_start=scheduled_start or lesson.scheduled_start,
        template=series.template.model_copy(update=template),
    )


def change_all(
    series: LessonSeries, lessons: list[Lesson], now: datetime = BEFORE_ALL, **overrides
) -> SeriesChange:
    rule = {
        "weekdays": series.rule.weekdays,
        "interval_weeks": series.rule.interval_weeks,
        "start_time": series.rule.start_time,
        "last_date": series.rule.last_date,
    }
    template = {name: overrides.pop(name) for name in overrides.keys() - rule.keys()}
    return series.change(
        lessons,
        now,
        **(rule | overrides),
        template=series.template.model_copy(update=template),
    )


def starts(lessons: list[Lesson]) -> list[datetime]:
    return [lesson.scheduled_start for lesson in lessons]


def ids(lessons: list[Lesson]) -> list[LessonId]:
    return [lesson.id for lesson in lessons]


class TestLessons:
    # GIVEN a series with every field set
    # WHEN its lessons are made
    # THEN there is a scheduled lesson for each start, with the fields of the series
    def test_copies_the_fields_of_the_series(self, make_rule, tutor_id):
        shared = {
            "workspace_id": WorkspaceId(uuid4()),
            "title": "Past simple",
            "description": "Bring the workbook",
            "meeting_url": "https://meet.google.com/abc-mnop-xyz",
            "duration_minutes": 90,
            "price": Money(amount=Decimal("150.00"), currency="PLN"),
        }
        series = LessonSeries(
            tutor_id=tutor_id, rule=make_rule(), template=LessonTemplate(**shared)
        )

        lessons = series.lessons()

        assert [lesson.scheduled_start for lesson in lessons] == series.rule.starts
        assert len({lesson.id for lesson in lessons}) == 3
        for lesson in lessons:
            assert {name: getattr(lesson, name) for name in shared} == shared
            assert (lesson.tutor_id, lesson.series_id) == (tutor_id, series.id)
            assert lesson.is_series_exception is False
            assert lesson.status is LessonStatus.SCHEDULED

    # GIVEN a daily series of the longest lessons
    # WHEN the clocks go forward between two of them
    # THEN no lesson overlaps the next one
    def test_longest_daily_lessons_do_not_overlap_when_a_day_has_23_hours(
        self, make_rule, tutor_id
    ):
        rule = make_rule(weekdays=tuple(Weekday), first_date=date(2027, 3, 26), end=4)

        template = LessonTemplate(duration_minutes=23 * 60)

        lessons = LessonSeries(tutor_id=tutor_id, rule=rule, template=template).lessons()

        assert all(
            earlier.scheduled_end <= later.scheduled_start for earlier, later in pairwise(lessons)
        )

    # GIVEN a duration of one minute over 23 hours
    # WHEN a series is made with it
    # THEN it is refused, because on the day of 23 hours the lessons would overlap
    def test_refuses_a_lesson_longer_than_the_shortest_day(self, make_rule, tutor_id):
        template = LessonTemplate(duration_minutes=23 * 60 + 1)

        with pytest.raises(ValidationError, match="lasts up to 1380 minutes"):
            LessonSeries(tutor_id=tutor_id, rule=make_rule(), template=template)


class TestChange:
    # GIVEN a series in which no lesson has started
    # WHEN every field but the days and the time is changed
    # THEN the series and all its lessons have the new values, without a split
    def test_changes_every_field_in_place(self, make_series):
        series, lessons = make_series()
        rule, old_starts = series.rule, starts(lessons)
        before = series.updated_at = BEFORE_ALL - timedelta(days=365)
        fields = {
            "workspace_id": WorkspaceId(uuid4()),
            "title": "Present perfect",
            "description": "Bring the workbook",
            "meeting_url": "https://meet.google.com/abc-mnop-xyz",
            "duration_minutes": 90,
            "price": Money(amount=Decimal("150.00"), currency="PLN"),
        }

        result = change_all(series, lessons, **fields)

        assert result == SeriesChange(None, [], lessons, [], [])
        assert starts(lessons) == old_starts
        assert series.rule == rule
        assert series.updated_at > before
        for changed in [series.template, *lessons]:
            assert {name: getattr(changed, name) for name in fields} == fields

    # GIVEN a series with a started lesson, an exception ahead and two regular lessons ahead
    # WHEN the title is changed
    # THEN only the regular lessons ahead get it, and the series is not split
    @pytest.mark.parametrize("now", [warsaw(9, 1), warsaw(9, 1, 19)])
    def test_leaves_started_lessons_and_exceptions_alone(self, make_series, now):
        series, lessons = make_series()
        lessons[1].mark_as_series_exception()
        rule = series.rule

        result = change_all(series, lessons, now, title="Present perfect")

        assert result == SeriesChange(None, [], lessons[2:], [], [])
        assert series.rule == rule
        assert [lesson.title for lesson in lessons] == [
            "Past simple",
            "Past simple",
            "Present perfect",
            "Present perfect",
        ]

    # GIVEN a series that ends on September 22, after its first lesson
    # WHEN the end moves three weeks later
    # THEN the new dates get lessons with the new title, and the first date of the rule stays
    def test_creates_lessons_up_to_a_later_end(self, make_series):
        series, lessons = make_series()

        result = change_all(
            series,
            lessons,
            warsaw(9, 2),
            last_date=date(2026, 10, 13),
            title="Present perfect",
        )

        assert result.earlier_series is None
        assert ids(result.updated_lessons) == ids(lessons[1:])
        assert starts(result.created_lessons) == [warsaw(9, 29), warsaw(10, 6), warsaw(10, 13)]
        assert {lesson.title for lesson in result.created_lessons} == {"Present perfect"}
        assert {lesson.series_id for lesson in result.created_lessons} == {series.id}
        assert series.rule.first_date == TUESDAY
        assert series.rule.last_date == date(2026, 10, 13)

    # GIVEN a series on the day of its second lesson, with an exception on the last date
    # WHEN the end moves to today, before the lesson of today or after it
    # THEN the later regular lesson is deleted, the lesson of today and the exception stay
    @pytest.mark.parametrize(("hour", "updated"), [(12, 1), (19, 0)])
    def test_deletes_lessons_after_an_earlier_end(self, make_series, hour, updated):
        series, lessons = make_series()
        lessons[3].mark_as_series_exception()

        result = change_all(series, lessons, warsaw(9, 8, hour), last_date=date(2026, 9, 8))

        assert result == SeriesChange(None, [], lessons[1 : 1 + updated], [], [lessons[2].id])
        assert local_dates(series.rule) == [date(2026, 9, 1), date(2026, 9, 8)]

    # GIVEN a series for Tuesday and Thursday in which no lesson has started
    # WHEN it changes to Tuesday and Friday at 9:00
    # THEN the Tuesdays keep their rows, the Thursdays are deleted and the Fridays are created
    def test_compares_the_old_and_the_new_dates_by_day(self, make_series):
        series, lessons = make_series(weekdays=(Weekday.TU, Weekday.TH), end=date(2026, 9, 11))
        tuesday_ids, thursday_ids = ids(lessons[::2]), ids(lessons[1::2])

        result = change_all(
            series, lessons, weekdays=(Weekday.TU, Weekday.FR), start_time=time(9, 0)
        )

        assert result.earlier_series is None
        assert ids(result.updated_lessons) == tuesday_ids
        assert starts(result.updated_lessons) == [warsaw(9, 1, 9), warsaw(9, 8, 9)]
        assert result.deleted_lesson_ids == thursday_ids
        assert starts(result.created_lessons) == [warsaw(9, 4, 9), warsaw(9, 11, 9)]

    # GIVEN a lesson that the tutor completed by hand before its start
    # WHEN the time of the series changes
    # THEN the lesson keeps its status and creation time
    def test_keeps_the_status_and_the_creation_time(self, make_series):
        series, lessons = make_series()
        lessons[0].change_status(LessonStatus.COMPLETED)
        created_at = lessons[0].created_at

        result = change_all(series, lessons, start_time=time(9, 0))

        assert result.updated_lessons[0].status is LessonStatus.COMPLETED
        assert result.updated_lessons[0].created_at == created_at

    # GIVEN a series with a date deleted by hand and a date whose lesson is an exception
    # WHEN the time and the end change
    # THEN these dates do not get a lesson, the dates after the old end do
    def test_does_not_bring_back_a_date_without_a_regular_lesson(self, make_series):
        series, lessons = make_series()
        lessons[2].mark_as_series_exception()

        result = change_all(
            series,
            [lessons[0], lessons[2], lessons[3]],
            start_time=time(9, 0),
            last_date=date(2026, 9, 29),
        )

        assert starts(result.updated_lessons) == [warsaw(9, 1, 9), warsaw(9, 22, 9)]
        assert starts(result.created_lessons) == [warsaw(9, 29, 9)]
        assert result.deleted_lesson_ids == []
        assert lessons[2].scheduled_start == warsaw(9, 15)

    # GIVEN an evening series in New York, where a lesson is already the next day in UTC
    # WHEN the time moves two hours earlier, to the same day in UTC
    # THEN all lessons keep their rows
    def test_compares_the_days_in_the_timezone_of_the_series(self, make_series):
        series, lessons = make_series(start_time=time(21, 0), timezone=NEW_YORK)
        old_starts = starts(lessons)

        result = change_all(series, lessons, start_time=time(19, 0))

        assert result == SeriesChange(None, [], lessons, [], [])
        assert starts(lessons) == [start - timedelta(hours=2) for start in old_starts]

    # GIVEN a series whose first two lessons have started, the second one is an exception
    # WHEN the time changes, at the start of the second lesson or a day later
    # THEN both go to a new series with the old values, and the rest keeps the id of the series
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 9)])
    def test_splits_started_lessons_off(self, make_series, now):
        series, lessons = make_series()
        lessons[1].mark_as_series_exception()
        lessons[3].mark_as_series_exception()
        before = series.model_copy()

        result = change_all(series, lessons, now, start_time=time(9, 0), title="Present perfect")

        assert result.earlier_series.id != before.id
        assert result.earlier_series == before.model_copy(
            update={"id": result.earlier_series.id, "rule": before.rule.before(warsaw(9, 15))}
        )
        assert result.earlier_lesson_ids == ids(lessons[:2])
        assert series.id == before.id
        assert series.rule.starts == [warsaw(9, 15, 9), warsaw(9, 22, 9)]
        assert ids(result.updated_lessons) == [lessons[2].id]
        assert result.created_lessons == result.deleted_lesson_ids == []
        assert starts(lessons) == [
            warsaw(9, 1),
            warsaw(9, 8),
            warsaw(9, 15, 9),
            warsaw(9, 22),
        ]

    # GIVEN a series for Tuesday and Thursday, after its first lesson
    # WHEN one part of it changes, or the same weekdays come in another order
    # THEN it is split only by the days, the interval, the time and the duration
    @pytest.mark.parametrize(
        ("overrides", "splits"),
        [
            ({"weekdays": (Weekday.TU,)}, True),
            ({"interval_weeks": 2}, True),
            ({"start_time": time(18, 30)}, True),
            ({"duration_minutes": 90}, True),
            ({"weekdays": (Weekday.TH, Weekday.TU)}, False),
            ({"last_date": date(2026, 9, 30)}, False),
            ({"title": "Present perfect"}, False),
        ],
    )
    def test_splits_only_when_the_pattern_or_the_duration_changes(
        self, make_series, overrides, splits
    ):
        series, lessons = make_series(weekdays=(Weekday.TU, Weekday.TH), end=8)

        result = change_all(series, lessons, warsaw(9, 1, 19), **overrides)

        assert (result.earlier_series is not None) is splits
        assert result.earlier_lesson_ids == ([lessons[0].id] if splits else [])
        assert (series.rule.first_date == TUESDAY) is not splits

    # GIVEN a series in which only an exception has started
    # WHEN the time or the duration changes
    # THEN the series changes in place and the exception stays in it
    @pytest.mark.parametrize("overrides", [{"start_time": time(9, 0)}, {"duration_minutes": 90}])
    def test_does_not_split_exceptions_off(self, make_series, overrides):
        series, lessons = make_series()
        lessons[0].mark_as_series_exception()

        result = change_all(series, lessons, warsaw(9, 2), **overrides)

        assert result == SeriesChange(None, [], lessons[1:], [], [])
        assert lessons[0].scheduled_start == warsaw(9, 1)
        assert lessons[0].duration_minutes == 60

    # GIVEN a series whose last lesson has started
    # WHEN it gets a new title
    # THEN the series is renamed and no lesson changes
    def test_renames_a_finished_series(self, make_series):
        series, lessons = make_series()
        rule = series.rule

        result = change_all(series, lessons, warsaw(10, 7), title="Present perfect")

        assert result == SeriesChange(None, [], [], [], [])
        assert series.template.title == "Present perfect"
        assert series.rule == rule
        assert {lesson.title for lesson in lessons} == {"Past simple"}

    # GIVEN a series that ended on September 22, more than two weeks ago
    # WHEN it gets a later end, alone or together with another weekday
    # THEN only dates ahead get lessons, and only the new weekday splits the series
    @pytest.mark.parametrize(
        ("overrides", "splits", "created_days"),
        [({}, False, [13, 20]), ({"weekdays": (Weekday.MO,)}, True, [12, 19])],
    )
    def test_continues_a_finished_series(self, make_series, overrides, splits, created_days):
        series, lessons = make_series()

        result = change_all(
            series, lessons, warsaw(10, 7), last_date=date(2026, 10, 20), **overrides
        )

        assert (result.earlier_series is not None) is splits
        assert starts(result.created_lessons) == [warsaw(10, day) for day in created_days]
        assert result.updated_lessons == result.deleted_lesson_ids == []

    # GIVEN a series on the day of its second lesson, two hours before the lesson at 18:00
    # WHEN the lesson of today is an exception and the time changes to 9:00, or today is dropped
    # THEN the change is accepted, because no regular lesson moves to the past
    @pytest.mark.parametrize(
        ("is_exception", "weekday", "deleted"),
        [(True, Weekday.TU, 0), (False, Weekday.WE, 3)],
    )
    def test_accepts_a_passed_time_when_today_has_no_lesson_to_move(
        self, make_series, is_exception, weekday, deleted
    ):
        series, lessons = make_series()
        lessons[1].is_series_exception = is_exception

        result = change_all(
            series,
            lessons,
            warsaw(9, 8, 16),
            weekdays=(weekday,),
            start_time=time(9, 0),
            last_date=date(2026, 9, 30),
        )

        assert len(result.deleted_lesson_ids) == deleted
        assert result.created_lessons[-1].scheduled_start > warsaw(9, 22)

    # GIVEN a series on the day of its second lesson, two hours before the lesson
    # WHEN the new end is wrong, no date is left, or the lesson of today moves to a passed time
    # THEN it is refused, and the series and its lessons stay as they are
    @pytest.mark.parametrize(
        "overrides",
        [
            {"last_date": date(2026, 9, 7)},
            {"last_date": TUESDAY + timedelta(weeks=52, days=1)},
            {"start_time": time(16, 0)},
            {"start_time": time(9, 0)},
            {"weekdays": (Weekday.MO,), "last_date": date(2026, 9, 13)},
        ],
        ids=["end-yesterday", "end-too-late", "now", "passed-today", "no-date-left"],
    )
    def test_refuses_without_changing_anything(self, make_series, overrides):
        series, lessons = make_series()
        before = series.model_copy(), [lesson.model_copy() for lesson in lessons]

        with pytest.raises(InvalidInputError):
            change_all(
                series, lessons, warsaw(9, 8, 16), **({"title": "Present perfect"} | overrides)
            )

        assert (series, lessons) == before

    # GIVEN a series whose first date was deleted by hand
    # WHEN the end moves to that date, before the first lesson that is left
    # THEN it is refused, because the series would have no lessons
    def test_refuses_to_delete_every_lesson(self, make_series):
        series, lessons = make_series()

        with pytest.raises(InvalidInputError):
            change_all(series, lessons[1:], last_date=TUESDAY)

    # GIVEN a started series whose lessons ahead were deleted by hand, all or all but an exception
    # WHEN the duration changes, which moves the started lesson to another series
    # THEN it is accepted only when the exception stays in the series
    def test_needs_a_lesson_after_a_split(self, make_series):
        series, lessons = make_series()
        lessons[3].mark_as_series_exception()

        with pytest.raises(InvalidInputError):
            change_all(series, lessons[:1], warsaw(9, 2), duration_minutes=90)
        result = change_all(series, [lessons[0], lessons[3]], warsaw(9, 2), duration_minutes=90)

        assert result.earlier_lesson_ids == [lessons[0].id]
        assert result.updated_lessons == result.created_lessons == []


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
        for changed in [series.template, *result.updated_lessons]:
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
        assert result.earlier_series.template.title == "Past simple"
        assert result.earlier_series.rule == rule.before(warsaw(9, 15))
        assert result.earlier_lesson_ids == ids(lessons[:2])
        assert [lesson.title for lesson in lessons[:2]] == ["Past simple"] * 2
        assert series.id == series_id
        assert series.template.title == "Present perfect"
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

        assert result == SeriesChange(None, [], [], [], [])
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

    # GIVEN a series for Tuesday of every second week
    # WHEN a lesson moves to the Sunday before it, which is in a week without lessons
    # THEN every lesson moves by two days, and none is deleted
    def test_moves_the_only_weekday_to_the_other_weeks(self, make_series):
        series, lessons = make_series(interval_weeks=2, end=date(2026, 10, 1))

        result = change(series, lessons[1], lessons, scheduled_start=warsaw(9, 13))

        assert starts(result.updated_lessons) == [warsaw(9, 13), warsaw(9, 27)]
        assert result.deleted_lesson_ids == []

    # GIVEN a series of every second week, or one of 52 weeks that starts on a Thursday
    # WHEN a lesson moves so that the last lesson of the other weekday is after the end
    # THEN it is refused, and the series and its lessons stay as they are
    @pytest.mark.parametrize(
        ("rule", "moved", "new_start"),
        [
            ({"interval_weeks": 2, "end": date(2026, 10, 1)}, 2, warsaw(9, 13)),
            ({"first_date": date(2026, 9, 3), "end": date(2027, 9, 2)}, 0, warsaw(8, 31)),
        ],
        ids=["other-weeks", "52-weeks"],
    )
    def test_refuses_to_delete_a_lesson_of_another_weekday(
        self, make_series, rule, moved, new_start
    ):
        series, lessons = make_series(weekdays=(Weekday.TU, Weekday.TH), **rule)
        old_rule, old_starts = series.rule, starts(lessons)

        with pytest.raises(InvalidInputError, match="lessons of the other days"):
            change(series, lessons[moved], lessons, scheduled_start=new_start)

        assert (series.rule, starts(lessons)) == (old_rule, old_starts)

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

        deleted, kept = series.cut_following(lessons[1], lessons, BEFORE_ALL)

        assert (deleted, kept) == (lessons[1:], [])
        assert series.id == series_id
        assert local_dates(series.rule) == [TUESDAY]
        assert series.updated_at > before

    # GIVEN a series whose second lesson has started, at this moment or an hour ago
    # WHEN it is cut at that lesson
    # THEN the started lesson and its date stay
    @pytest.mark.parametrize("now", [warsaw(9, 8), warsaw(9, 8, 19)])
    def test_keeps_a_started_lesson(self, make_series, now):
        series, lessons = make_series()

        deleted, kept = series.cut_following(lessons[1], lessons, now)

        assert (deleted, kept) == (lessons[2:], [])
        assert series.rule.last_date == date(2026, 9, 8)

    # GIVEN a started series whose only lesson ahead is an exception
    # WHEN it is cut at the first lesson
    # THEN the exception is deleted
    def test_deletes_a_lone_exception(self, make_series):
        series, lessons = make_series()
        lessons[3].mark_as_series_exception()

        deleted, kept = series.cut_following(lessons[0], lessons, warsaw(9, 16))

        assert (deleted, kept) == ([lessons[3]], [])

    # GIVEN a series in which no lesson has started
    # WHEN it is cut at the first lesson
    # THEN all lessons are deleted and the rule ends on its first date
    def test_ends_on_the_first_date_when_nothing_is_before_the_cut(self, make_series):
        series, lessons = make_series()

        deleted, kept = series.cut_following(lessons[0], lessons, BEFORE_ALL)

        assert (deleted, kept) == (lessons, [])
        assert series.rule.last_date == series.rule.first_date == TUESDAY

    # GIVEN a series with a lesson cancelled with payment and a lesson completed ahead of time
    # WHEN it is cut at the lesson before them or at the cancelled one
    # THEN both are kept, the other following lessons are deleted, and the rule ends before the cut
    @pytest.mark.parametrize("position", [1, 2])
    def test_keeps_the_charged_lessons(self, make_series, position):
        series, lessons = make_series(end=5)
        lessons[2].change_status(LessonStatus.CANCELLED, chargeable=True)
        lessons[3].change_status(LessonStatus.COMPLETED)

        deleted, kept = series.cut_following(lessons[position], lessons, BEFORE_ALL)

        assert deleted == [*lessons[position:2], lessons[4]]
        assert kept == lessons[2:4]
        assert local_dates(series.rule) == [
            TUESDAY + timedelta(weeks=week) for week in range(position)
        ]

    # GIVEN a series whose last lesson has started or was cancelled with payment
    # WHEN it is cut at that lesson
    # THEN it is refused and the rule stays
    @pytest.mark.parametrize(
        ("now", "chargeable"),
        [(warsaw(9, 22), False), (BEFORE_ALL, True)],
        ids=["started", "charged"],
    )
    def test_refuses_when_nothing_is_left(self, make_series, now, chargeable):
        series, lessons = make_series()
        rule = series.rule
        if chargeable:
            lessons[3].change_status(LessonStatus.CANCELLED, chargeable=True)

        with pytest.raises(InvalidInputError):
            series.cut_following(lessons[3], lessons, now)

        assert series.rule == rule


class TestEnd:
    # GIVEN a series whose second lesson starts right now
    # WHEN it ends without lessons ahead
    # THEN the rule ends on the date of that lesson, and the template stays
    def test_ends_on_the_last_started_lesson(self, make_series):
        series, _ = make_series()
        template = series.template
        before = series.updated_at = BEFORE_ALL - timedelta(days=365)

        series.end([], warsaw(9, 8))

        assert local_dates(series.rule) == [TUESDAY, date(2026, 9, 8)]
        assert series.template == template
        assert series.updated_at > before

    # GIVEN a regular or a cancelled lesson that stays, and a later lesson of another series
    # WHEN the series ends, and later gets its old last date back
    # THEN the rule ends on the date of the lesson that stays, and this date is not created again
    @pytest.mark.parametrize("status", [LessonStatus.COMPLETED, LessonStatus.CANCELLED])
    def test_ends_on_the_last_lesson_that_stays(self, make_series, status):
        series, lessons = make_series()
        _, others = make_series()
        last_date = series.rule.last_date
        lessons[1].change_status(status, chargeable=True)

        series.end([lessons[1], others[3]], BEFORE_ALL)
        ended_on = series.rule.last_date
        extended = change_all(series, [lessons[1]], last_date=last_date)

        assert ended_on == date(2026, 9, 8)
        assert starts(extended.created_lessons) == starts(lessons[2:])
