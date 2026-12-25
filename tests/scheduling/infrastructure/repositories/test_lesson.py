import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.errors import ResourceConflictError, ResourceNotFoundError
from lumen.scheduling.domain.lesson import LessonStatus, MeetingPlatform
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.shared.domain.ids import LessonId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money

from ..conftest import SCHEDULED_START

PRICE = Money(amount=Decimal("150.00"), currency="PLN")
DAY_START = SCHEDULED_START - timedelta(hours=17)
DAY_END = DAY_START + timedelta(days=1)
DAY = timedelta(days=1)


@pytest.fixture
def list_day(lessons, tutor_id):
    async def query(status=None, workspace_id=None):
        return await lessons.list_in_range(tutor_id, DAY_START, DAY_END, status, workspace_id)

    return query


class TestSave:
    async def test_round_trips_a_standalone_lesson(self, lessons, lesson):
        await lessons.create(lesson)

        assert await lessons.get_by_id(lesson.id) == lesson

    async def test_round_trips_every_field(self, lessons, make_lesson, workspace):
        lesson = make_lesson(
            workspace_id=workspace.id,
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.lumen.io/abc",
            price=PRICE,
        )

        await lessons.create(lesson)

        assert await lessons.get_by_id(lesson.id) == lesson

    async def test_round_trips_the_outcome(self, lessons, lesson):
        await lessons.create(lesson)
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        await lessons.update(lesson)
        loaded = await lessons.get_by_id(lesson.id)

        assert loaded.status is LessonStatus.CANCELLED
        assert loaded.chargeable is True

    @pytest.mark.parametrize(
        ("platform", "meeting_id"),
        [(MeetingPlatform.GOOGLE_MEET, "spaces/jQCFfuBOdN5z"), (MeetingPlatform.ZOOM, "857460")],
        ids=["google-meet", "zoom"],
    )
    async def test_round_trips_the_generated_meeting(
        self, lessons, make_lesson, platform, meeting_id
    ):
        lesson = make_lesson(meeting_platform=platform, meeting_id=meeting_id)

        await lessons.create(lesson)
        loaded = await lessons.get_by_id(lesson.id)

        assert loaded.meeting_platform is platform
        assert loaded.meeting_id == meeting_id

    async def test_an_update_keeps_the_generated_meeting(self, lessons, make_lesson):
        lesson = make_lesson(meeting_platform=MeetingPlatform.ZOOM, meeting_id="85746065432")
        await lessons.create(lesson)
        loaded = await lessons.get_by_id(lesson.id)

        loaded.update(
            workspace_id=None,
            title="Moved",
            description=None,
            meeting_url=loaded.meeting_url,
            scheduled_start=loaded.scheduled_start,
            duration_minutes=45,
            price=None,
        )
        await lessons.update(loaded)

        loaded = await lessons.get_by_id(lesson.id)
        assert loaded.meeting_platform is MeetingPlatform.ZOOM
        assert loaded.meeting_id == "85746065432"

    async def test_updates_an_existing_lesson_instead_of_inserting(self, lessons, lesson, list_day):
        await lessons.create(lesson)

        lesson.title = "Renamed"
        await lessons.update(lesson)

        assert (await lessons.get_by_id(lesson.id)).title == "Renamed"
        assert len(await list_day()) == 1

    async def test_answers_none_for_an_unknown_id(self, lessons):
        assert await lessons.get_by_id(LessonId(uuid4())) is None


class TestGetForTutor:
    async def test_answers_the_lesson_of_the_tutor(self, lessons, lesson, tutor_id):
        await lessons.create(lesson)

        assert await lessons.get_for_tutor(tutor_id, lesson.id) == lesson

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_raises_one_error_for_a_missing_and_a_foreign_lesson(
        self, lessons, make_lesson, tutor_id, other_tutor_id, owner
    ):
        foreign = make_lesson(tutor_id=other_tutor_id)
        for lesson in (make_lesson(), foreign):
            await lessons.create(lesson)
        lesson_id = foreign.id if owner == "foreign" else LessonId(uuid4())

        with pytest.raises(ResourceNotFoundError) as error:
            await lessons.get_for_tutor(tutor_id, lesson_id)

        assert str(error.value) == f"Lesson not found: {lesson_id}"


class TestDelete:
    async def test_removes_the_lesson(self, lessons, lesson):
        await lessons.create(lesson)

        await lessons.delete(lesson.id)

        assert await lessons.get_by_id(lesson.id) is None

    async def test_keeps_the_other_lessons(self, lessons, make_lesson, list_day):
        removed = make_lesson()
        kept = make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2))
        for lesson in (removed, kept):
            await lessons.create(lesson)

        await lessons.delete(removed.id)

        assert await list_day() == [kept]

    async def test_stays_quiet_for_an_unknown_id(self, lessons):
        await lessons.delete(LessonId(uuid4()))


class TestListInRange:
    async def test_orders_the_lessons_by_start(self, lessons, make_lesson, tutor_id):
        later = make_lesson(scheduled_start=SCHEDULED_START + timedelta(days=1))
        earlier = make_lesson(scheduled_start=SCHEDULED_START - timedelta(days=1))
        for lesson in (later, earlier):
            await lessons.create(lesson)

        found = await lessons.list_in_range(
            tutor_id,
            SCHEDULED_START - timedelta(days=2),
            SCHEDULED_START + timedelta(days=2),
            None,
            None,
        )

        assert found == [earlier, later]

    async def test_skips_the_lessons_of_another_tutor(
        self, lessons, make_lesson, other_tutor_id, list_day
    ):
        mine = make_lesson()
        await lessons.create(mine)
        await lessons.create(make_lesson(tutor_id=other_tutor_id))

        assert await list_day() == [mine]

    async def test_skips_the_lessons_outside_the_range(self, lessons, make_lesson, list_day):
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START - timedelta(days=3)))
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(days=3)))

        assert await list_day() == []

    async def test_excludes_a_lesson_starting_exactly_at_the_end(
        self, lessons, make_lesson, tutor_id
    ):
        await lessons.create(make_lesson(scheduled_start=DAY_END))

        assert await lessons.list_in_range(tutor_id, DAY_START, DAY_END, None, None) == []

    async def test_includes_a_lesson_running_into_the_range(self, lessons, make_lesson, list_day):
        crossing = make_lesson(
            scheduled_start=DAY_START - timedelta(minutes=30), duration_minutes=60
        )
        await lessons.create(crossing)

        assert await list_day() == [crossing]

    async def test_answers_an_empty_list_for_a_tutor_without_lessons(self, list_day):
        assert await list_day() == []


class TestFilters:
    async def test_keeps_only_the_lessons_of_the_given_workspace(
        self, lessons, make_lesson, workspace, list_day
    ):
        attached = make_lesson(workspace_id=workspace.id)
        await lessons.create(attached)
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2)))

        assert await list_day(workspace_id=workspace.id) == [attached]

    async def test_answers_an_empty_list_for_a_workspace_without_lessons(
        self, lessons, make_lesson, list_day
    ):
        await lessons.create(make_lesson())

        assert await list_day(workspace_id=WorkspaceId(uuid4())) == []

    async def test_keeps_only_the_lessons_with_the_given_status(
        self, lessons, make_lesson, list_day
    ):
        cancelled = make_lesson(status=LessonStatus.CANCELLED)
        await lessons.create(cancelled)
        await lessons.create(make_lesson())

        assert await list_day(status=LessonStatus.CANCELLED) == [cancelled]

    async def test_combines_both_filters(self, lessons, make_lesson, workspace, list_day):
        attached = make_lesson(workspace_id=workspace.id)
        await lessons.create(attached)
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2)))

        found = await list_day(status=LessonStatus.COMPLETED, workspace_id=workspace.id)

        assert found == [attached]


class TestReportedStatusFilter:
    @pytest.fixture
    def list_around_now(self, lessons, tutor_id):
        async def query(status):
            now = utcnow()
            return await lessons.list_in_range(
                tutor_id, now - timedelta(days=1), now + timedelta(days=1), status, None
            )

        return query

    @pytest.fixture
    async def finished(self, lessons, make_lesson):
        lesson = make_lesson(scheduled_start=utcnow() - timedelta(hours=3))
        await lessons.create(lesson)
        return lesson

    @pytest.fixture
    async def upcoming(self, lessons, make_lesson):
        lesson = make_lesson(scheduled_start=utcnow() + timedelta(hours=3))
        await lessons.create(lesson)
        return lesson

    @pytest.fixture
    async def running(self, lessons, make_lesson):
        lesson = make_lesson(scheduled_start=utcnow() - timedelta(minutes=30))
        await lessons.create(lesson)
        return lesson

    async def test_treats_a_finished_lesson_as_completed(
        self, list_around_now, finished, upcoming, running
    ):
        assert await list_around_now(LessonStatus.COMPLETED) == [finished]

    async def test_keeps_the_unfinished_lessons_scheduled(
        self, list_around_now, finished, running, upcoming
    ):
        assert await list_around_now(LessonStatus.SCHEDULED) == [running, upcoming]

    async def test_includes_a_lesson_completed_ahead_of_time(
        self, lessons, list_around_now, upcoming
    ):
        upcoming.change_status(LessonStatus.COMPLETED)
        await lessons.update(upcoming)

        assert await list_around_now(LessonStatus.COMPLETED) == [upcoming]
        assert await list_around_now(LessonStatus.SCHEDULED) == []

    async def test_keeps_a_finished_cancelled_lesson_out_of_the_completed(
        self, lessons, list_around_now, finished
    ):
        finished.change_status(LessonStatus.CANCELLED)
        await lessons.update(finished)

        assert await list_around_now(LessonStatus.COMPLETED) == []
        assert await list_around_now(LessonStatus.CANCELLED) == [finished]


class TestWorkspaceLink:
    async def test_detaches_the_lesson_when_the_workspace_is_deleted(
        self, lessons, session, make_lesson, workspace
    ):
        lesson = make_lesson(workspace_id=workspace.id)
        await lessons.create(lesson)

        await session.execute(sa.text("DELETE FROM workspace WHERE id = :id"), {"id": workspace.id})

        assert (await lessons.get_by_id(lesson.id)).workspace_id is None


class TestListBillable:
    async def test_lists_the_priced_lessons_of_a_workspace_before_the_cutoff(
        self, lessons, make_lesson, workspace, tutor_id
    ):
        billable = make_lesson(workspace_id=workspace.id, price=PRICE)
        chargeable_cancellation = make_lesson(
            workspace_id=workspace.id,
            price=PRICE,
            scheduled_start=SCHEDULED_START + timedelta(hours=2),
            status=LessonStatus.CANCELLED,
            chargeable=True,
        )
        for lesson in (
            billable,
            chargeable_cancellation,
            make_lesson(price=PRICE, scheduled_start=SCHEDULED_START + timedelta(hours=4)),
            make_lesson(
                workspace_id=workspace.id, scheduled_start=SCHEDULED_START + timedelta(hours=6)
            ),
            make_lesson(workspace_id=workspace.id, price=PRICE, status=LessonStatus.CANCELLED),
            make_lesson(
                workspace_id=workspace.id, price=PRICE, scheduled_start=SCHEDULED_START + DAY
            ),
        ):
            await lessons.create(lesson)

        listed = await lessons.list_billable(tutor_id, SCHEDULED_START + timedelta(hours=12))

        assert [lesson.id for lesson in listed] == [billable.id, chargeable_cancellation.id]

    async def test_skips_the_lessons_of_another_tutor(
        self, lessons, make_lesson, workspace, other_tutor_id
    ):
        await lessons.create(make_lesson(workspace_id=workspace.id, price=PRICE))

        assert await lessons.list_billable(other_tutor_id, SCHEDULED_START + DAY) == []


class TestListUpcomingIds:
    async def test_lists_the_lessons_still_ahead(self, lessons, make_lesson, tutor_id):
        upcoming = make_lesson(scheduled_start=utcnow() + timedelta(days=1))
        running = make_lesson(scheduled_start=utcnow() - timedelta(minutes=30))
        await lessons.create(upcoming)
        await lessons.create(running)

        assert sorted(await lessons.list_upcoming_ids(tutor_id)) == sorted(
            [upcoming.id, running.id]
        )

    async def test_skips_ended_and_cancelled_lessons(self, lessons, make_lesson, tutor_id):
        await lessons.create(make_lesson(scheduled_start=utcnow() - timedelta(days=1)))
        cancelled = make_lesson(scheduled_start=utcnow() + timedelta(days=1))
        await lessons.create(cancelled)
        cancelled.change_status(LessonStatus.CANCELLED)
        await lessons.update(cancelled)

        assert await lessons.list_upcoming_ids(tutor_id) == []

    async def test_skips_lessons_of_other_tutors(self, lessons, make_lesson, other_tutor_id):
        await lessons.create(make_lesson(scheduled_start=utcnow() + timedelta(days=1)))

        assert await lessons.list_upcoming_ids(other_tutor_id) == []


class TestOverlap:
    async def test_rejects_a_lesson_on_the_same_slot(self, lessons, make_lesson):
        booked = make_lesson()
        await lessons.create(booked)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.create(make_lesson())

        assert error.value.conflicting_id == booked.id

    async def test_rejects_a_lesson_running_into_another(self, lessons, make_lesson):
        booked = make_lesson()
        await lessons.create(booked)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.create(
                make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=30))
            )

        assert error.value.conflicting_id == booked.id

    async def test_allows_a_lesson_starting_when_another_ends(self, lessons, make_lesson, list_day):
        await lessons.create(make_lesson())
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=60)))
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START - timedelta(minutes=60)))

        assert len(await list_day()) == 3

    async def test_lets_a_cancelled_lesson_free_its_slot(self, lessons, make_lesson, list_day):
        cancelled = make_lesson()
        await lessons.create(cancelled)
        cancelled.change_status(LessonStatus.CANCELLED)
        await lessons.update(cancelled)

        await lessons.create(make_lesson())

        assert len(await list_day()) == 2

    async def test_rejects_restoring_a_cancelled_lesson_onto_a_taken_slot(
        self, lessons, make_lesson
    ):
        cancelled = make_lesson()
        await lessons.create(cancelled)
        cancelled.change_status(LessonStatus.CANCELLED)
        await lessons.update(cancelled)
        booked = make_lesson()
        await lessons.create(booked)
        cancelled.change_status(LessonStatus.SCHEDULED)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.update(cancelled)

        assert error.value.conflicting_id == booked.id

    async def test_allows_another_tutor_on_the_same_slot(
        self, lessons, make_lesson, other_tutor_id
    ):
        await lessons.create(make_lesson())

        await lessons.create(make_lesson(tutor_id=other_tutor_id))

    async def test_rejects_moving_a_lesson_onto_another(self, lessons, make_lesson):
        booked = make_lesson()
        moved = make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2))
        await lessons.create(booked)
        await lessons.create(moved)
        moved.scheduled_start = SCHEDULED_START + timedelta(minutes=45)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.update(moved)

        assert error.value.conflicting_id == booked.id

    async def test_rejects_stretching_a_lesson_over_the_next_one(self, lessons, make_lesson):
        stretched = make_lesson()
        following = make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=60))
        await lessons.create(stretched)
        await lessons.create(following)
        stretched.duration_minutes = 90

        with pytest.raises(ResourceConflictError) as error:
            await lessons.update(stretched)

        assert error.value.conflicting_id == following.id

    async def test_lets_a_lesson_be_updated_in_place(self, lessons, make_lesson):
        lesson = make_lesson()
        await lessons.create(lesson)
        lesson.duration_minutes = 45

        await lessons.update(lesson)

        assert (await lessons.get_by_id(lesson.id)).duration_minutes == 45

    async def test_keeps_one_of_two_concurrent_bookings(self, session, make_lesson, list_day):
        await session.commit()

        async def book() -> None:
            async with AsyncSession(session.bind) as own:
                await SqlAlchemyLessonRepository(own).create(make_lesson())
                await own.commit()

        outcomes = await asyncio.gather(book(), book(), return_exceptions=True)

        assert sorted(type(outcome).__name__ for outcome in outcomes) == [
            "NoneType",
            "ResourceConflictError",
        ]
        assert len(await list_day()) == 1
