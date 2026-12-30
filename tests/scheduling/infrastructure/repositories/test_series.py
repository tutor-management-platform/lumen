from datetime import date, time, timedelta
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError

from lumen.scheduling.domain.lesson import LessonStatus
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonSeriesSummary, LessonTemplate
from lumen.scheduling.infrastructure.models import LessonSeriesModel
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.scheduling.infrastructure.repositories.series import SqlAlchemyLessonSeriesRepository
from lumen.shared.domain.ids import LessonSeriesId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError

DAY = timedelta(days=1)


@pytest.fixture
def store_series(series_repo, lessons, make_series, make_lesson):
    async def store(*starts, **overrides):
        series = make_series(**overrides)
        await series_repo.create(series)
        for start in starts:
            await lessons.create(make_lesson(series_id=series.id, scheduled_start=start))
        return series

    return store


class TestCreate:
    # GIVEN a series with only the required fields
    # WHEN it is stored and read back
    # THEN the stored series is the same and has no lessons
    async def test_round_trips_the_required_fields(self, series_repo, make_series, tutor_id):
        series = make_series()

        await series_repo.create(series)

        assert await series_repo.get_for_tutor(tutor_id, series.id) == LessonSeriesSummary(
            series, next_lesson_start=None, started_lessons=0, remaining_lessons=0
        )

    # GIVEN a series with every field filled
    # WHEN it is stored and read back
    # THEN the stored series is the same
    async def test_round_trips_every_field(self, series_repo, make_series, tutor_id, workspace):
        series = make_series(
            workspace_id=workspace.id,
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://zoom.us/j/85746065432",
            price=Money(amount=Decimal("150.00"), currency="PLN"),
        )

        await series_repo.create(series)

        assert (await series_repo.get_for_tutor(tutor_id, series.id)).series == series

    # GIVEN a rule in Auckland, where the local date of a lesson is not its UTC date
    # WHEN a series with this rule is stored and read back
    # THEN the rule has the same days, time, dates and timezone
    async def test_round_trips_a_rule_in_another_timezone(self, series_repo, make_series, tutor_id):
        rule = RecurrenceRule(
            weekdays=(Weekday.MO, Weekday.TH),
            interval_weeks=2,
            start_time=time(8, 30),
            timezone=ZoneInfo("Pacific/Auckland"),
            first_date=date(2026, 9, 7),
            last_date=date(2027, 1, 14),
        )
        series = make_series(rule=rule)

        await series_repo.create(series)

        assert (await series_repo.get_for_tutor(tutor_id, series.id)).series.rule == rule


class TestUpdate:
    # GIVEN two stored series
    # WHEN the fields and the rule of one of them are changed and updated
    # THEN the new values are read back, and the other series is the same
    async def test_updates_only_the_given_series(self, series_repo, store_series, tutor_id):
        changed, untouched = await store_series(), await store_series()
        changed.template = LessonTemplate(
            title="Renamed",
            duration_minutes=90,
            price=Money(amount=Decimal("150.00"), currency="PLN"),
        )
        changed.rule = RecurrenceRule(
            weekdays=(Weekday.TH,),
            interval_weeks=2,
            start_time=time(8, 30),
            timezone=ZoneInfo("Europe/Warsaw"),
            first_date=date(2026, 9, 3),
            last_date=date(2026, 11, 26),
        )

        await series_repo.update(changed)

        assert (await series_repo.get_for_tutor(tutor_id, changed.id)).series == changed
        assert (await series_repo.get_for_tutor(tutor_id, untouched.id)).series == untouched


class TestDeleteIfEmpty:
    # GIVEN a series without lessons and another series
    # WHEN the first one is deleted if it is empty
    # THEN it is gone, and the other one stays
    async def test_deletes_a_series_without_lessons(self, series_repo, store_series, tutor_id):
        empty, other = await store_series(), await store_series()

        await series_repo.delete_if_empty(empty.id)

        assert [item.series for item in await series_repo.list_for_tutor(tutor_id)] == [other]

    # GIVEN a series whose only lesson is cancelled or was changed on its own
    # WHEN the series is deleted if it is empty
    # THEN the series and its lesson stay
    @pytest.mark.parametrize(
        "values",
        [{"status": LessonStatus.CANCELLED}, {"is_series_exception": True}],
        ids=["cancelled", "exception"],
    )
    async def test_keeps_a_series_with_any_lesson(
        self, series_repo, lessons, store_series, make_lesson, values
    ):
        series = await store_series()
        lesson = make_lesson(series_id=series.id, **values)
        await lessons.create(lesson)

        await series_repo.delete_if_empty(series.id)

        assert await lessons.list_for_update(series.id) == [lesson]


class TestGetById:
    # GIVEN two stored series
    # WHEN one of them is read by id
    # THEN it is the same series
    async def test_answers_the_series(self, series_repo, store_series):
        series, _ = await store_series(), await store_series()

        assert await series_repo.get_by_id(series.id) == series

    # GIVEN no series
    # WHEN a series is read by an unknown id
    # THEN the answer is none
    async def test_answers_none_for_an_unknown_id(self, series_repo):
        assert await series_repo.get_by_id(LessonSeriesId(uuid4())) is None


class TestGetForUpdate:
    # GIVEN a series that does not exist or belongs to another tutor
    # WHEN the tutor reads it for an update
    # THEN the error is the same "not found" in both cases
    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_raises_one_error_for_a_missing_and_a_foreign_series(
        self, series_repo, store_series, tutor_id, other_tutor_id, owner
    ):
        await store_series()
        foreign = await store_series(tutor_id=other_tutor_id)
        series_id = foreign.id if owner == "foreign" else LessonSeriesId(uuid4())

        with pytest.raises(ResourceNotFoundError) as error:
            await series_repo.get_for_update(tutor_id, series_id)

        assert str(error.value) == f"Lesson series not found: {series_id}"

    # GIVEN a series that the session has loaded, and that another transaction has renamed since
    # WHEN it is read for an update
    # THEN it has the new title
    async def test_reads_a_loaded_series_again(
        self, session, series_repo, store_series, other_session, tutor_id
    ):
        series = await store_series()
        loaded = await session.get(LessonSeriesModel, series.id)
        await session.commit()
        series.template = LessonTemplate(title="Renamed", duration_minutes=60)
        await SqlAlchemyLessonSeriesRepository(other_session).update(series)
        await other_session.commit()
        assert loaded.title is None

        assert await series_repo.get_for_update(tutor_id, series.id) == series

    # GIVEN a transaction that has read a series for an update
    # WHEN another transaction adds a lesson to the series or reads the series for an update
    # THEN the lesson is added, and the second read is blocked
    async def test_locks_the_series_and_not_its_new_lessons(
        self, session, series_repo, store_series, other_session, make_lesson, tutor_id
    ):
        series = await store_series()
        await session.commit()
        await series_repo.get_for_update(tutor_id, series.id)

        await SqlAlchemyLessonRepository(other_session).create(make_lesson(series_id=series.id))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await SqlAlchemyLessonSeriesRepository(other_session).get_for_update(
                tutor_id, series.id
            )


class TestSummary:
    # GIVEN a series with started, upcoming and cancelled lessons, one of them starting right now
    # WHEN it is read
    # THEN the lesson starting now is started, and the cancelled ones are neither counted nor next
    async def test_counts_the_lessons_and_names_the_next_one(
        self, session, series_repo, lessons, store_series, make_lesson, tutor_id
    ):
        now = await session.scalar(sa.select(sa.func.now()))
        series = await store_series(now - DAY, now, now + 2 * DAY, now + 3 * DAY, now + 4 * DAY)
        for days in (-2, 1):
            await lessons.create(
                make_lesson(
                    series_id=series.id,
                    scheduled_start=now + days * DAY,
                    status=LessonStatus.CANCELLED,
                )
            )

        assert await series_repo.get_for_tutor(tutor_id, series.id) == LessonSeriesSummary(
            series, next_lesson_start=now + 2 * DAY, started_lessons=2, remaining_lessons=3
        )


class TestGetForTutor:
    # GIVEN a series that does not exist or belongs to another tutor
    # WHEN the tutor reads it by id
    # THEN the error is the same "not found" in both cases
    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_raises_one_error_for_a_missing_and_a_foreign_series(
        self, series_repo, store_series, tutor_id, other_tutor_id, owner
    ):
        await store_series()
        foreign = await store_series(tutor_id=other_tutor_id)
        series_id = foreign.id if owner == "foreign" else LessonSeriesId(uuid4())

        with pytest.raises(ResourceNotFoundError) as error:
            await series_repo.get_for_tutor(tutor_id, series_id)

        assert str(error.value) == f"Lesson series not found: {series_id}"


class TestListForTutor:
    # GIVEN two series with lessons ahead, one with only a past lesson and one without lessons
    # WHEN the series of the tutor are listed
    # THEN the nearest next lesson is first, the series without one are last by id, in one statement
    async def test_orders_the_series_by_the_next_lesson(
        self, series_repo, store_series, make_series, tutor_id, statements
    ):
        now = utcnow()
        first_id, second_id = sorted(make_series().id for _ in range(2))
        empty = await store_series(id=second_id)
        ended = await store_series(now - 3 * DAY, id=first_id)
        later = await store_series(now - 2 * DAY, now + 5 * DAY)
        sooner = await store_series(now + 2 * DAY, now + 9 * DAY)
        statements.clear()

        listed = await series_repo.list_for_tutor(tutor_id)

        assert [(item.series, item.started_lessons, item.remaining_lessons) for item in listed] == [
            (sooner, 0, 2),
            (later, 1, 1),
            (ended, 1, 0),
            (empty, 0, 0),
        ]
        assert len(statements) == 1

    # GIVEN a series of the tutor
    # WHEN another tutor lists the series
    # THEN the list is empty
    async def test_skips_the_series_of_another_tutor(
        self, series_repo, store_series, other_tutor_id
    ):
        await store_series(utcnow() + DAY)

        assert await series_repo.list_for_tutor(other_tutor_id) == []


class TestListUpcomingIds:
    # GIVEN a series with lessons ahead, one with a running lesson, an ended one and an empty one
    # WHEN the ids of the upcoming series are listed
    # THEN the first two are returned, each of them once
    async def test_lists_the_series_with_a_lesson_that_has_not_ended(
        self, series_repo, store_series, tutor_id
    ):
        now = utcnow()
        ahead = await store_series(now + DAY, now + 8 * DAY)
        running = await store_series(now - 7 * DAY, now - timedelta(minutes=30))
        await store_series(now - 8 * DAY, now - DAY)
        await store_series()

        assert sorted(await series_repo.list_upcoming_ids(tutor_id)) == sorted(
            [ahead.id, running.id]
        )

    # GIVEN a series with an ended lesson, whose only lesson ahead is an exception or is cancelled
    # WHEN the ids of the upcoming series are listed
    # THEN the list is empty
    @pytest.mark.parametrize(
        "status", [LessonStatus.SCHEDULED, LessonStatus.CANCELLED], ids=["exception", "cancelled"]
    )
    async def test_skips_a_series_with_only_an_exception_ahead(
        self, series_repo, lessons, store_series, make_lesson, tutor_id, status
    ):
        series = await store_series(utcnow() - DAY)
        await lessons.create(
            make_lesson(
                series_id=series.id,
                is_series_exception=True,
                status=status,
                scheduled_start=utcnow() + DAY,
            )
        )

        assert await series_repo.list_upcoming_ids(tutor_id) == []

    # GIVEN a series of the tutor with a lesson ahead
    # WHEN the ids of the upcoming series of another tutor are listed
    # THEN the list is empty
    async def test_skips_the_series_of_another_tutor(
        self, series_repo, store_series, other_tutor_id
    ):
        await store_series(utcnow() + DAY)

        assert await series_repo.list_upcoming_ids(other_tutor_id) == []


class TestWorkspaceLink:
    # GIVEN a series of a class
    # WHEN the class is deleted in the database
    # THEN the series stays without a class
    async def test_detaches_the_series_when_the_workspace_is_deleted(
        self, session, series_repo, store_series, tutor_id, workspace
    ):
        series = await store_series(workspace_id=workspace.id)

        await session.execute(sa.text("DELETE FROM workspace WHERE id = :id"), {"id": workspace.id})

        summary = await series_repo.get_for_tutor(tutor_id, series.id)
        assert summary.series.template.workspace_id is None


class TestListUpcomingForUpdate:
    # GIVEN series with lessons ahead: two of the class, and two others, one with a lesson in it
    # WHEN the upcoming series of the class are listed for an update
    # THEN the series of the class and the one with a lesson in the class are returned
    async def test_lists_the_series_that_touch_the_workspace(
        self, series_repo, lessons, store_series, make_lesson, tutor_id, workspace
    ):
        now = utcnow()
        regular = await store_series(now + DAY, now + 2 * DAY, workspace_id=workspace.id)
        moved_out = await store_series(now + 3 * DAY, workspace_id=workspace.id)
        moved_in = await store_series()
        await lessons.create(
            make_lesson(
                series_id=moved_in.id,
                is_series_exception=True,
                workspace_id=workspace.id,
                scheduled_start=now + 4 * DAY,
            )
        )
        await store_series(now + 5 * DAY)

        listed = await series_repo.list_upcoming_for_update(tutor_id, workspace.id, now)

        assert listed == sorted([regular, moved_out, moved_in], key=lambda item: item.id)

    # GIVEN a series of the class whose last lesson starts right now
    # WHEN the upcoming series of the class are listed for an update
    # THEN the list is empty
    async def test_skips_a_series_without_a_lesson_ahead(
        self, series_repo, store_series, tutor_id, workspace
    ):
        now = utcnow()
        await store_series(now - DAY, now, workspace_id=workspace.id)

        assert await series_repo.list_upcoming_for_update(tutor_id, workspace.id, now) == []

    # GIVEN a series of the class with a lesson ahead
    # WHEN another tutor lists the upcoming series of the class for an update
    # THEN the list is empty
    async def test_skips_the_series_of_another_tutor(
        self, series_repo, store_series, other_tutor_id, workspace
    ):
        now = utcnow()
        await store_series(now + DAY, workspace_id=workspace.id)

        assert await series_repo.list_upcoming_for_update(other_tutor_id, workspace.id, now) == []

    # GIVEN a transaction that has listed the upcoming series for an update
    # WHEN another transaction reads one of them for an update
    # THEN the read is blocked
    async def test_locks_the_series(
        self, session, series_repo, store_series, other_session, tutor_id, workspace
    ):
        now = utcnow()
        series = await store_series(now + DAY, workspace_id=workspace.id)
        await session.commit()

        await series_repo.list_upcoming_for_update(tutor_id, workspace.id, now)

        with pytest.raises(DBAPIError, match="lock timeout"):
            await SqlAlchemyLessonSeriesRepository(other_session).get_for_update(
                tutor_id, series.id
            )
