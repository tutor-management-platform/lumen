import asyncio
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.scheduling.domain.lesson import LessonStatus, MeetingPlatform
from lumen.scheduling.infrastructure.models import CalendarEventModel, LessonModel
from lumen.scheduling.infrastructure.repositories.calendar import SqlAlchemyCalendarEventRepository
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.shared.domain.ids import LessonId, WorkspaceId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import (
    ResourceConflictError,
    ResourceNotFoundError,
    ScheduleConflict,
    ScheduleConflictError,
)
from lumen.workspace.domain.workspace import Workspace
from lumen.workspace.infrastructure.repositories.workspace import SqlAlchemyWorkspaceRepository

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


@pytest.fixture
def store_series(series_repo, make_series):
    async def store():
        series = make_series()
        await series_repo.create(series)
        return series

    return store


class TestSave:
    # GIVEN a lesson outside a class
    # WHEN it is stored and read back
    # THEN the stored lesson is the same
    async def test_round_trips_a_standalone_lesson(self, lessons, lesson):
        await lessons.create(lesson)

        assert await lessons.get_by_id(lesson.id) == lesson

    # GIVEN a lesson with every field filled
    # WHEN it is stored and read back
    # THEN the stored lesson is the same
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

    # GIVEN a lesson of a series that was changed on its own
    # WHEN it is stored and read back
    # THEN the series and the exception flag are the same
    async def test_round_trips_the_series(self, lessons, series_repo, make_lesson, make_series):
        series = make_series()
        await series_repo.create(series)
        lesson = make_lesson(series_id=series.id, is_series_exception=True)

        await lessons.create(lesson)
        loaded = await lessons.get_by_id(lesson.id)

        assert loaded.series_id == series.id
        assert loaded.is_series_exception is True

    # GIVEN a stored lesson
    # WHEN it is cancelled with a charge and updated
    # THEN the status and the charge are read back
    async def test_round_trips_the_outcome(self, lessons, lesson):
        await lessons.create(lesson)
        lesson.change_status(LessonStatus.CANCELLED, chargeable=True)

        await lessons.update(lesson)
        loaded = await lessons.get_by_id(lesson.id)

        assert loaded.status is LessonStatus.CANCELLED
        assert loaded.chargeable is True

    # GIVEN a lesson with a meeting generated in Google Meet or Zoom
    # WHEN it is stored and read back
    # THEN the platform and the id of the meeting are the same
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

    # GIVEN a stored lesson with a Zoom meeting
    # WHEN its other fields are changed and updated
    # THEN the platform and the id of the meeting stay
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

    # GIVEN a stored lesson
    # WHEN its title is changed and updated
    # THEN the new title is read back, and there is still one lesson
    async def test_updates_an_existing_lesson_instead_of_inserting(self, lessons, lesson, list_day):
        await lessons.create(lesson)

        lesson.title = "Renamed"
        await lessons.update(lesson)

        assert (await lessons.get_by_id(lesson.id)).title == "Renamed"
        assert len(await list_day()) == 1

    # GIVEN an id that belongs to no lesson
    # WHEN it is read
    # THEN nothing is returned
    async def test_answers_none_for_an_unknown_id(self, lessons):
        assert await lessons.get_by_id(LessonId(uuid4())) is None


class TestGetForTutor:
    # GIVEN a stored lesson of the tutor
    # WHEN the tutor reads it by id
    # THEN the lesson is returned
    async def test_answers_the_lesson_of_the_tutor(self, lessons, lesson, tutor_id):
        await lessons.create(lesson)

        assert await lessons.get_for_tutor(tutor_id, lesson.id) == lesson

    # GIVEN a lesson that does not exist or belongs to another tutor
    # WHEN the tutor reads it by id
    # THEN the error is the same "not found" in both cases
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
    # GIVEN a stored lesson
    # WHEN it is deleted
    # THEN it can no longer be read
    async def test_removes_the_lesson(self, lessons, lesson):
        await lessons.create(lesson)

        await lessons.delete(lesson.id)

        assert await lessons.get_by_id(lesson.id) is None

    # GIVEN two stored lessons
    # WHEN one of them is deleted
    # THEN the other stays
    async def test_keeps_the_other_lessons(self, lessons, make_lesson, list_day):
        removed = make_lesson()
        kept = make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2))
        for lesson in (removed, kept):
            await lessons.create(lesson)

        await lessons.delete(removed.id)

        assert await list_day() == [kept]

    # GIVEN an id that belongs to no lesson
    # WHEN it is deleted
    # THEN nothing happens and no error is raised
    async def test_stays_quiet_for_an_unknown_id(self, lessons):
        await lessons.delete(LessonId(uuid4()))


class TestListInRange:
    # GIVEN two lessons stored in the wrong order
    # WHEN the lessons of a range are listed
    # THEN they are ordered by their start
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

    # GIVEN a lesson of the tutor and one of another tutor at the same time
    # WHEN the tutor lists the lessons of the day
    # THEN only the own lesson is returned
    async def test_skips_the_lessons_of_another_tutor(
        self, lessons, make_lesson, other_tutor_id, list_day
    ):
        mine = make_lesson()
        await lessons.create(mine)
        await lessons.create(make_lesson(tutor_id=other_tutor_id))

        assert await list_day() == [mine]

    # GIVEN a lesson before the day and a lesson after it
    # WHEN the lessons of the day are listed
    # THEN the list is empty
    async def test_skips_the_lessons_outside_the_range(self, lessons, make_lesson, list_day):
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START - timedelta(days=3)))
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(days=3)))

        assert await list_day() == []

    # GIVEN a lesson that starts exactly at the end of the range
    # WHEN the lessons of the range are listed
    # THEN the list is empty
    async def test_excludes_a_lesson_starting_exactly_at_the_end(
        self, lessons, make_lesson, tutor_id
    ):
        await lessons.create(make_lesson(scheduled_start=DAY_END))

        assert await lessons.list_in_range(tutor_id, DAY_START, DAY_END, None, None) == []

    # GIVEN a lesson that starts before the range and ends inside it
    # WHEN the lessons of the range are listed
    # THEN the lesson is returned
    async def test_includes_a_lesson_running_into_the_range(self, lessons, make_lesson, list_day):
        crossing = make_lesson(
            scheduled_start=DAY_START - timedelta(minutes=30), duration_minutes=60
        )
        await lessons.create(crossing)

        assert await list_day() == [crossing]

    # GIVEN a tutor without lessons
    # WHEN the lessons of the day are listed
    # THEN the list is empty
    async def test_answers_an_empty_list_for_a_tutor_without_lessons(self, list_day):
        assert await list_day() == []


class TestFilters:
    # GIVEN a lesson of a class and a lesson outside it
    # WHEN the lessons are filtered by this class
    # THEN only the lesson of the class is returned
    async def test_keeps_only_the_lessons_of_the_given_workspace(
        self, lessons, make_lesson, workspace, list_day
    ):
        attached = make_lesson(workspace_id=workspace.id)
        await lessons.create(attached)
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2)))

        assert await list_day(workspace_id=workspace.id) == [attached]

    # GIVEN a lesson outside a class
    # WHEN the lessons are filtered by a class without lessons
    # THEN the list is empty
    async def test_answers_an_empty_list_for_a_workspace_without_lessons(
        self, lessons, make_lesson, list_day
    ):
        await lessons.create(make_lesson())

        assert await list_day(workspace_id=WorkspaceId(uuid4())) == []

    # GIVEN a cancelled lesson and one that is not
    # WHEN the lessons are filtered by the status "cancelled"
    # THEN only the cancelled one is returned
    async def test_keeps_only_the_lessons_with_the_given_status(
        self, lessons, make_lesson, list_day
    ):
        cancelled = make_lesson(status=LessonStatus.CANCELLED)
        await lessons.create(cancelled)
        await lessons.create(make_lesson())

        assert await list_day(status=LessonStatus.CANCELLED) == [cancelled]

    # GIVEN a finished lesson of a class and one outside it
    # WHEN the lessons are filtered by the status "completed" and by the class
    # THEN only the lesson of the class is returned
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

    # GIVEN a finished, an upcoming and a running lesson, none of them completed by hand
    # WHEN the lessons are filtered by the status "completed"
    # THEN only the finished one is returned
    async def test_treats_a_finished_lesson_as_completed(
        self, list_around_now, finished, upcoming, running
    ):
        assert await list_around_now(LessonStatus.COMPLETED) == [finished]

    # GIVEN a finished, a running and an upcoming lesson
    # WHEN the lessons are filtered by the status "scheduled"
    # THEN the running and the upcoming ones are returned
    async def test_keeps_the_unfinished_lessons_scheduled(
        self, list_around_now, finished, running, upcoming
    ):
        assert await list_around_now(LessonStatus.SCHEDULED) == [running, upcoming]

    # GIVEN an upcoming lesson that the tutor completed by hand
    # WHEN the lessons are filtered by "completed" and by "scheduled"
    # THEN it is among the completed and not among the scheduled
    async def test_includes_a_lesson_completed_ahead_of_time(
        self, lessons, list_around_now, upcoming
    ):
        upcoming.change_status(LessonStatus.COMPLETED)
        await lessons.update(upcoming)

        assert await list_around_now(LessonStatus.COMPLETED) == [upcoming]
        assert await list_around_now(LessonStatus.SCHEDULED) == []

    # GIVEN a cancelled lesson whose time has passed
    # WHEN the lessons are filtered by "completed" and by "cancelled"
    # THEN it is among the cancelled and not among the completed
    async def test_keeps_a_finished_cancelled_lesson_out_of_the_completed(
        self, lessons, list_around_now, finished
    ):
        finished.change_status(LessonStatus.CANCELLED)
        await lessons.update(finished)

        assert await list_around_now(LessonStatus.COMPLETED) == []
        assert await list_around_now(LessonStatus.CANCELLED) == [finished]


class TestWorkspaceLink:
    # GIVEN a lesson of a class
    # WHEN the class is deleted in the database
    # THEN the lesson stays without a class
    async def test_detaches_the_lesson_when_the_workspace_is_deleted(
        self, lessons, session, make_lesson, workspace
    ):
        lesson = make_lesson(workspace_id=workspace.id)
        await lessons.create(lesson)

        await session.execute(sa.text("DELETE FROM workspace WHERE id = :id"), {"id": workspace.id})

        assert (await lessons.get_by_id(lesson.id)).workspace_id is None


class TestSeriesLink:
    # GIVEN a lesson of a series
    # WHEN the series is deleted in the database
    # THEN the lesson stays without a series
    async def test_detaches_the_lesson_when_the_series_is_deleted(
        self, lessons, series_repo, session, make_lesson, make_series
    ):
        series = make_series()
        await series_repo.create(series)
        lesson = make_lesson(series_id=series.id)
        await lessons.create(lesson)

        await session.execute(
            sa.text("DELETE FROM lesson_series WHERE id = :id"), {"id": series.id}
        )

        assert (await lessons.get_by_id(lesson.id)).series_id is None


class TestListBillable:
    # GIVEN two billable lessons, and others without a class, price or charge, or after the cutoff
    # WHEN the billable lessons before the cutoff are listed
    # THEN only the two billable ones are returned, a charged cancellation among them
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

    # GIVEN a billable lesson of the tutor
    # WHEN the billable lessons of another tutor are listed
    # THEN the list is empty
    async def test_skips_the_lessons_of_another_tutor(
        self, lessons, make_lesson, workspace, other_tutor_id
    ):
        await lessons.create(make_lesson(workspace_id=workspace.id, price=PRICE))

        assert await lessons.list_billable(other_tutor_id, SCHEDULED_START + DAY) == []

    # GIVEN a lesson cancelled with payment due, planned after the cutoff
    # WHEN the billable lessons before the cutoff are listed
    # THEN the cancellation is charged already
    async def test_charges_a_cancellation_planned_after_the_cutoff(
        self, lessons, make_lesson, workspace, tutor_id
    ):
        planned = make_lesson(
            workspace_id=workspace.id,
            price=PRICE,
            scheduled_start=SCHEDULED_START + DAY,
            status=LessonStatus.CANCELLED,
            chargeable=True,
        )
        await lessons.create(planned)

        listed = await lessons.list_billable(tutor_id, SCHEDULED_START)

        assert [lesson.id for lesson in listed] == [planned.id]

    # GIVEN a lesson after the cutoff that the tutor marked completed ahead of time
    # WHEN the billable lessons before the cutoff are listed
    # THEN the completed lesson is charged already
    async def test_charges_a_lesson_completed_ahead_of_the_cutoff(
        self, lessons, make_lesson, workspace, tutor_id
    ):
        completed = make_lesson(
            workspace_id=workspace.id,
            price=PRICE,
            scheduled_start=SCHEDULED_START + DAY,
            status=LessonStatus.COMPLETED,
        )
        await lessons.create(completed)

        listed = await lessons.list_billable(tutor_id, SCHEDULED_START)

        assert [lesson.id for lesson in listed] == [completed.id]


class TestInWorkspaces:
    @pytest.fixture
    async def other_workspace(self, session, other_tutor_id) -> Workspace:
        workspace = Workspace(tutor_id=other_tutor_id, name="Physics")
        await SqlAlchemyWorkspaceRepository(session).create(workspace)
        return workspace

    # GIVEN lessons of two tutors in their classes, one without a class, one in a third class
    # WHEN the lessons of the first two classes are listed for a day
    # THEN the lessons of both classes on that day are returned in order of their start
    async def test_lists_the_lessons_of_the_workspaces_in_the_range(
        self, lessons, make_lesson, workspace, other_workspace, other_tutor_id, tutor_id
    ):
        later = make_lesson(
            workspace_id=other_workspace.id,
            tutor_id=other_tutor_id,
            scheduled_start=SCHEDULED_START + timedelta(hours=2),
        )
        first = make_lesson(workspace_id=workspace.id)
        unrelated = Workspace(tutor_id=tutor_id, name="Chemistry")
        await SqlAlchemyWorkspaceRepository(lessons.session).create(unrelated)
        for lesson in (
            later,
            first,
            make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=4)),
            make_lesson(workspace_id=unrelated.id, scheduled_start=SCHEDULED_START - DAY),
            make_lesson(workspace_id=workspace.id, scheduled_start=SCHEDULED_START + DAY),
        ):
            await lessons.create(lesson)

        listed = await lessons.list_in_workspaces(
            [workspace.id, other_workspace.id, unrelated.id], DAY_START, DAY_END, None, None
        )

        assert [lesson.id for lesson in listed] == [first.id, later.id]

    # GIVEN a cancelled and a scheduled lesson of a class
    # WHEN the cancelled lessons of the class are listed
    # THEN only the cancelled one is returned
    async def test_filters_by_status(self, lessons, make_lesson, workspace):
        cancelled = make_lesson(workspace_id=workspace.id, status=LessonStatus.CANCELLED)
        await lessons.create(cancelled)
        await lessons.create(
            make_lesson(workspace_id=workspace.id, scheduled_start=SCHEDULED_START + DAY / 2)
        )

        listed = await lessons.list_in_workspaces(
            [workspace.id], DAY_START, DAY_END, LessonStatus.CANCELLED, None
        )

        assert [lesson.id for lesson in listed] == [cancelled.id]

    # GIVEN a lesson in each of two classes
    # WHEN the lessons are listed for both classes narrowed to one, and to a class not among them
    # THEN the lesson of that one class is returned, and nothing for the other
    async def test_narrows_to_one_of_the_workspaces(
        self, lessons, make_lesson, workspace, other_workspace, other_tutor_id
    ):
        own = make_lesson(workspace_id=workspace.id)
        await lessons.create(own)
        await lessons.create(
            make_lesson(
                workspace_id=other_workspace.id,
                tutor_id=other_tutor_id,
                scheduled_start=SCHEDULED_START + timedelta(hours=2),
            )
        )

        narrowed = await lessons.list_in_workspaces(
            [workspace.id, other_workspace.id], DAY_START, DAY_END, None, workspace.id
        )
        outside = await lessons.list_in_workspaces(
            [other_workspace.id], DAY_START, DAY_END, None, workspace.id
        )

        assert ([lesson.id for lesson in narrowed], outside) == ([own.id], [])

    # GIVEN a lesson of a class
    # WHEN the lessons of no class are listed
    # THEN the list is empty
    async def test_lists_nothing_for_no_workspace(self, lessons, make_lesson, workspace):
        await lessons.create(make_lesson(workspace_id=workspace.id))

        assert await lessons.list_in_workspaces([], DAY_START, DAY_END, None, None) == []

    # GIVEN a lesson of a class and one without a class
    # WHEN each is opened within the class
    # THEN the first is returned, and the second is not found
    async def test_gets_only_a_lesson_of_the_workspaces(self, lessons, make_lesson, workspace):
        own = make_lesson(workspace_id=workspace.id)
        loose = make_lesson(scheduled_start=SCHEDULED_START + DAY)
        await lessons.create(own)
        await lessons.create(loose)

        assert (await lessons.get_in_workspaces([workspace.id], own.id)).id == own.id
        with pytest.raises(ResourceNotFoundError, match="Lesson"):
            await lessons.get_in_workspaces([workspace.id], loose.id)

    # GIVEN a lesson of a class
    # WHEN it is opened without any class to see
    # THEN it is not found
    async def test_gets_nothing_without_workspaces(self, lessons, make_lesson, workspace):
        own = make_lesson(workspace_id=workspace.id)
        await lessons.create(own)

        with pytest.raises(ResourceNotFoundError, match="Lesson"):
            await lessons.get_in_workspaces([], own.id)


class TestListUpcomingIds:
    # GIVEN an upcoming and a running lesson
    # WHEN the ids of the upcoming lessons are listed
    # THEN both are returned
    async def test_lists_the_lessons_still_ahead(self, lessons, make_lesson, tutor_id):
        upcoming = make_lesson(scheduled_start=utcnow() + timedelta(days=1))
        running = make_lesson(scheduled_start=utcnow() - timedelta(minutes=30))
        await lessons.create(upcoming)
        await lessons.create(running)

        assert sorted(await lessons.list_upcoming_ids(tutor_id)) == sorted(
            [upcoming.id, running.id]
        )

    # GIVEN a lesson that has ended and a cancelled one
    # WHEN the ids of the upcoming lessons are listed
    # THEN the list is empty
    async def test_skips_ended_and_cancelled_lessons(self, lessons, make_lesson, tutor_id):
        await lessons.create(make_lesson(scheduled_start=utcnow() - timedelta(days=1)))
        cancelled = make_lesson(scheduled_start=utcnow() + timedelta(days=1))
        await lessons.create(cancelled)
        cancelled.change_status(LessonStatus.CANCELLED)
        await lessons.update(cancelled)

        assert await lessons.list_upcoming_ids(tutor_id) == []

    # GIVEN an upcoming lesson of the tutor
    # WHEN the ids of the upcoming lessons of another tutor are listed
    # THEN the list is empty
    async def test_skips_lessons_of_other_tutors(self, lessons, make_lesson, other_tutor_id):
        await lessons.create(make_lesson(scheduled_start=utcnow() + timedelta(days=1)))

        assert await lessons.list_upcoming_ids(other_tutor_id) == []

    # GIVEN a series with an upcoming lesson, exception and cancelled lesson
    # WHEN the ids of the upcoming lessons are listed
    # THEN only the exception is returned
    async def test_skips_the_lessons_that_follow_a_series(
        self, lessons, make_lesson, store_series, tutor_id
    ):
        series = await store_series()
        exception = make_lesson(
            series_id=series.id, is_series_exception=True, scheduled_start=utcnow() + DAY
        )
        cancelled = make_lesson(
            series_id=series.id,
            is_series_exception=True,
            status=LessonStatus.CANCELLED,
            scheduled_start=utcnow() + 2 * DAY,
        )
        regular = make_lesson(series_id=series.id, scheduled_start=utcnow() + 3 * DAY)
        await lessons.create_many([exception, cancelled, regular])

        assert await lessons.list_upcoming_ids(tutor_id) == [exception.id]


class TestOverlap:
    # GIVEN a stored lesson
    # WHEN another lesson is stored at the same time
    # THEN it is refused, and the error names the stored lesson
    async def test_rejects_a_lesson_on_the_same_slot(self, lessons, make_lesson):
        booked = make_lesson()
        await lessons.create(booked)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.create(make_lesson())

        assert error.value.conflicting_id == booked.id

    # GIVEN a stored lesson of one hour
    # WHEN another lesson is stored that starts in the middle of it
    # THEN it is refused, and the error names the stored lesson
    async def test_rejects_a_lesson_running_into_another(self, lessons, make_lesson):
        booked = make_lesson()
        await lessons.create(booked)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.create(
                make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=30))
            )

        assert error.value.conflicting_id == booked.id

    # GIVEN a stored lesson
    # WHEN one lesson is stored right after it and one right before it
    # THEN all three are kept
    async def test_allows_a_lesson_starting_when_another_ends(self, lessons, make_lesson, list_day):
        await lessons.create(make_lesson())
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=60)))
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START - timedelta(minutes=60)))

        assert len(await list_day()) == 3

    # GIVEN a cancelled lesson
    # WHEN another lesson is stored at the same time
    # THEN both are kept
    async def test_lets_a_cancelled_lesson_free_its_slot(self, lessons, make_lesson, list_day):
        cancelled = make_lesson()
        await lessons.create(cancelled)
        cancelled.change_status(LessonStatus.CANCELLED)
        await lessons.update(cancelled)

        await lessons.create(make_lesson())

        assert len(await list_day()) == 2

    # GIVEN a cancelled lesson and a new lesson at the same time
    # WHEN the cancelled one is scheduled again
    # THEN it is refused, and the error names the new lesson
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

    # GIVEN a stored lesson of the tutor
    # WHEN another tutor stores a lesson at the same time
    # THEN the database accepts it
    async def test_allows_another_tutor_on_the_same_slot(
        self, lessons, make_lesson, other_tutor_id
    ):
        await lessons.create(make_lesson())

        await lessons.create(make_lesson(tutor_id=other_tutor_id))

    # GIVEN two lessons at different times
    # WHEN one of them is moved into the time of the other
    # THEN it is refused, and the error names the other lesson
    async def test_rejects_moving_a_lesson_onto_another(self, lessons, make_lesson):
        booked = make_lesson()
        moved = make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=2))
        await lessons.create(booked)
        await lessons.create(moved)
        moved.scheduled_start = SCHEDULED_START + timedelta(minutes=45)

        with pytest.raises(ResourceConflictError) as error:
            await lessons.update(moved)

        assert error.value.conflicting_id == booked.id

    # GIVEN two lessons one right after the other
    # WHEN the first one is made longer
    # THEN it is refused, and the error names the second lesson
    async def test_rejects_stretching_a_lesson_over_the_next_one(self, lessons, make_lesson):
        stretched = make_lesson()
        following = make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=60))
        await lessons.create(stretched)
        await lessons.create(following)
        stretched.duration_minutes = 90

        with pytest.raises(ResourceConflictError) as error:
            await lessons.update(stretched)

        assert error.value.conflicting_id == following.id

    # GIVEN a stored lesson
    # WHEN it is made shorter at the same time
    # THEN it is accepted, because a lesson does not overlap with itself
    async def test_lets_a_lesson_be_updated_in_place(self, lessons, make_lesson):
        lesson = make_lesson()
        await lessons.create(lesson)
        lesson.duration_minutes = 45

        await lessons.update(lesson)

        assert (await lessons.get_by_id(lesson.id)).duration_minutes == 45

    # GIVEN a free time
    # WHEN two transactions store a lesson at this time at once
    # THEN one lesson is kept, and the other is refused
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


class TestFindConflicts:
    # GIVEN two booked days, one of them with two lessons in the same hour
    # WHEN three new lessons, given out of order, are checked
    # THEN each booked day has one conflict with its earliest lesson, by date, from one statement
    async def test_names_the_earliest_lesson_of_each_taken_date(
        self, lessons, make_lesson, statements
    ):
        late, early, next_week = (
            make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=30)),
            make_lesson(scheduled_start=SCHEDULED_START - timedelta(minutes=30)),
            make_lesson(scheduled_start=SCHEDULED_START + 7 * DAY),
        )
        for lesson in (late, early, next_week):
            await lessons.create(lesson)
        planned = [make_lesson(scheduled_start=SCHEDULED_START + days * DAY) for days in (14, 7, 0)]
        statements.clear()

        conflicts = await lessons.find_conflicts(planned)

        assert conflicts == [
            ScheduleConflict(SCHEDULED_START, early.id),
            ScheduleConflict(SCHEDULED_START + 7 * DAY, next_week.id),
        ]
        assert len(statements) == 1

    # GIVEN a cancelled lesson, a lesson of another tutor, and lessons right before and after
    # WHEN a new lesson at this time is checked
    # THEN there is no conflict
    async def test_skips_the_lessons_that_leave_the_time_free(
        self, lessons, make_lesson, other_tutor_id
    ):
        for lesson in (
            make_lesson(status=LessonStatus.CANCELLED),
            make_lesson(tutor_id=other_tutor_id),
            make_lesson(scheduled_start=SCHEDULED_START - timedelta(minutes=60)),
            make_lesson(scheduled_start=SCHEDULED_START + timedelta(minutes=60)),
        ):
            await lessons.create(lesson)

        assert await lessons.find_conflicts([make_lesson()]) == []

    # GIVEN two stored lessons one right after the other
    # WHEN both are moved half an hour later and checked together
    # THEN there is no conflict, because the checked lessons do not count
    async def test_skips_the_stored_versions_of_the_given_lessons(self, lessons, make_lesson):
        moved = [make_lesson(scheduled_start=SCHEDULED_START + timedelta(hours=h)) for h in (0, 1)]
        for lesson in moved:
            await lessons.create(lesson)
            lesson.scheduled_start += timedelta(minutes=30)

        assert await lessons.find_conflicts(moved) == []

    # GIVEN a stored lesson
    # WHEN an empty list is checked
    # THEN there is no conflict
    async def test_answers_an_empty_list_for_no_lessons(self, lessons, lesson):
        await lessons.create(lesson)

        assert await lessons.find_conflicts([]) == []


class TestCreateMany:
    # GIVEN a lesson for every day of a year
    # WHEN they are stored together
    # THEN one INSERT stores them all
    async def test_stores_a_year_of_lessons_in_one_statement(
        self, lessons, make_lesson, tutor_id, statements
    ):
        year = [make_lesson(scheduled_start=SCHEDULED_START + n * DAY) for n in range(365)]

        await lessons.create_many(year)

        assert len([sql for sql in statements if sql.startswith("INSERT INTO lesson ")]) == 1
        assert (
            await lessons.list_in_range(tutor_id, DAY_START, DAY_START + 365 * DAY, None, None)
            == year
        )

    # GIVEN three dates, two of them already booked
    # WHEN lessons on all three are stored together
    # THEN the error lists both dates, no lesson is kept, and the session can store the free one
    async def test_stores_nothing_when_a_date_is_taken(self, lessons, make_lesson, tutor_id):
        booked = [make_lesson(scheduled_start=SCHEDULED_START + days * DAY) for days in (7, 14)]
        await lessons.create_many(booked)
        planned = [make_lesson(scheduled_start=SCHEDULED_START + days * DAY) for days in (0, 7, 14)]

        with pytest.raises(ScheduleConflictError) as error:
            await lessons.create_many(planned)

        assert error.value.conflicts == [
            ScheduleConflict(lesson.scheduled_start, lesson.id) for lesson in booked
        ]
        await lessons.create_many(planned[:1])
        assert await lessons.list_in_range(
            tutor_id, DAY_START, DAY_START + 15 * DAY, None, None
        ) == [planned[0], *booked]

    # GIVEN two new lessons that overlap each other and nothing stored
    # WHEN they are stored together
    # THEN the error of the database is raised, because there is no stored lesson to name
    async def test_raises_the_database_error_when_the_given_lessons_overlap(
        self, lessons, make_lesson
    ):
        with pytest.raises(IntegrityError):
            await lessons.create_many([make_lesson(), make_lesson()])

    # GIVEN a transaction that stored lessons on two dates and is not committed
    # WHEN a second transaction stores lessons on the same dates and the first one commits
    # THEN the second one is refused with both dates
    async def test_lists_the_dates_lost_to_a_concurrent_transaction(self, session, make_lesson):
        await session.commit()
        first, second = (
            [make_lesson(scheduled_start=SCHEDULED_START + days * DAY) for days in (0, 7)]
            for _ in range(2)
        )

        async with AsyncSession(session.bind) as winner, AsyncSession(session.bind) as loser:
            await SqlAlchemyLessonRepository(winner).create_many(first)
            attempt = asyncio.create_task(SqlAlchemyLessonRepository(loser).create_many(second))
            async with asyncio.timeout(10):
                while not attempt.done() and not await session.scalar(
                    sa.text("SELECT count(*) FROM pg_locks WHERE NOT granted")
                ):
                    pass
            assert not attempt.done()
            await winner.commit()

            with pytest.raises(ScheduleConflictError) as error:
                await attempt

        assert error.value.conflicts == [
            ScheduleConflict(lesson.scheduled_start, lesson.id) for lesson in first
        ]


class TestUpdateMany:
    # GIVEN a planned and a completed lesson that swap their times
    # WHEN they are updated together
    # THEN both are stored with their statuses, although each one enters the old time of the other
    async def test_swaps_the_times_of_two_lessons(self, lessons, make_lesson, tutor_id):
        planned = make_lesson(scheduled_start=DAY_START)
        completed = make_lesson(scheduled_start=DAY_START + DAY, status=LessonStatus.COMPLETED)
        await lessons.create_many([planned, completed])
        planned.scheduled_start, completed.scheduled_start = (
            completed.scheduled_start,
            planned.scheduled_start,
        )

        await lessons.update_many([planned, completed])

        assert await lessons.list_in_range(
            tutor_id, DAY_START, DAY_START + 2 * DAY, None, None
        ) == [completed, planned]

    # GIVEN thirty daily lessons
    # WHEN they are updated together
    # THEN all of them are stored, and they were sent as one batch
    async def test_writes_the_lessons_in_one_batch(self, session, lessons, make_lesson, tutor_id):
        changed = [make_lesson(scheduled_start=DAY_START + n * DAY) for n in range(30)]
        await lessons.create_many(changed)
        for lesson in changed:
            lesson.title = "Moved"
            lesson.price = PRICE
        batches = []

        @sa.event.listens_for(session.bind.sync_engine, "before_cursor_execute")
        def record(connection, cursor, statement, parameters, context, executemany):
            if statement.startswith("UPDATE") and executemany:
                batches.append(len(parameters))

        await lessons.update_many(changed)

        assert batches == [30]
        assert (
            await lessons.list_in_range(tutor_id, DAY_START, DAY_START + 30 * DAY, None, None)
            == changed
        )

    # GIVEN three weekly lessons and a booked lesson on the new time of the second one
    # WHEN all three are moved together
    # THEN the error names this date and the booked lesson, nothing is moved, and the session works
    async def test_changes_nothing_when_a_date_is_taken(self, lessons, make_lesson, tutor_id):
        weekly = [make_lesson(scheduled_start=SCHEDULED_START + n * 7 * DAY) for n in range(3)]
        booked = make_lesson(scheduled_start=SCHEDULED_START + 7 * DAY + timedelta(hours=2))
        await lessons.create_many([*weekly, booked])
        moved = [
            lesson.model_copy(
                update={"scheduled_start": lesson.scheduled_start + timedelta(hours=2)}
            )
            for lesson in weekly
        ]

        with pytest.raises(ScheduleConflictError) as error:
            await lessons.update_many(moved)

        assert error.value.conflicts == [ScheduleConflict(booked.scheduled_start, booked.id)]
        await lessons.update_many(moved[:1])
        assert await lessons.list_in_range(
            tutor_id, DAY_START, DAY_START + 15 * DAY, None, None
        ) == [moved[0], weekly[1], booked, weekly[2]]


class TestMoveToSeries:
    # GIVEN three lessons of one series
    # WHEN two of them are moved to another series
    # THEN only these two are in the new series
    async def test_moves_only_the_given_lessons(self, lessons, make_lesson, store_series):
        old, new = await store_series(), await store_series()
        first, second, third = stored = [
            make_lesson(series_id=old.id, scheduled_start=SCHEDULED_START + n * DAY)
            for n in range(3)
        ]
        await lessons.create_many(stored)

        await lessons.move_to_series([first.id, second.id], new.id)

        assert [lesson.id for lesson in await lessons.list_for_update(new.id)] == [
            first.id,
            second.id,
        ]
        assert await lessons.list_for_update(old.id) == [third]

    # GIVEN a lesson that was read before it moved to another series
    # WHEN the old copy is changed and updated, alone or in a batch
    # THEN the change is stored, and the lesson stays in the new series
    @pytest.mark.parametrize("batch", [False, True], ids=["update", "update-many"])
    async def test_a_later_update_does_not_move_the_lesson_back(
        self, lessons, make_lesson, store_series, batch
    ):
        old, new = await store_series(), await store_series()
        lesson = make_lesson(series_id=old.id)
        await lessons.create(lesson)
        await lessons.move_to_series([lesson.id], new.id)
        lesson.title = "Renamed"
        lesson.is_series_exception = True

        await (lessons.update_many([lesson]) if batch else lessons.update(lesson))

        assert await lessons.list_for_update(new.id) == [
            lesson.model_copy(update={"series_id": new.id})
        ]


class TestDetachFromSeries:
    # GIVEN a series with a lesson and a cancelled exception, another series and a standalone lesson
    # WHEN the lessons are detached from the first series, and it is deleted if it is empty
    # THEN they are standalone with their other values, the series is gone, and the rest is the same
    async def test_detaches_only_the_lessons_of_the_series(
        self, lessons, series_repo, make_lesson, store_series, tutor_id
    ):
        series, other = await store_series(), await store_series()
        regular = make_lesson(series_id=series.id, title="Past simple", price=PRICE)
        exception = make_lesson(
            series_id=series.id,
            is_series_exception=True,
            status=LessonStatus.CANCELLED,
            scheduled_start=SCHEDULED_START + DAY,
        )
        untouched = [
            make_lesson(
                series_id=other.id,
                is_series_exception=True,
                scheduled_start=SCHEDULED_START + 2 * DAY,
            ),
            make_lesson(scheduled_start=SCHEDULED_START + 3 * DAY),
        ]
        await lessons.create_many([regular, exception, *untouched])

        await lessons.detach_from_series(series.id)
        await series_repo.delete_if_empty(series.id)

        assert await lessons.list_in_range(
            tutor_id, DAY_START, DAY_START + 4 * DAY, None, None
        ) == [
            regular.model_copy(update={"series_id": None}),
            exception.model_copy(update={"series_id": None, "is_series_exception": False}),
            *untouched,
        ]
        assert [item.series for item in await series_repo.list_for_tutor(tutor_id)] == [other]


class TestDeleteMany:
    # GIVEN three stored lessons
    # WHEN two of them are deleted together
    # THEN the third one stays
    async def test_removes_only_the_given_lessons(self, lessons, make_lesson, tutor_id):
        first, second, third = stored = [
            make_lesson(scheduled_start=SCHEDULED_START + n * DAY) for n in range(3)
        ]
        await lessons.create_many(stored)

        await lessons.delete_many([first.id, third.id])

        assert await lessons.list_in_range(
            tutor_id, DAY_START, DAY_START + 3 * DAY, None, None
        ) == [second]


class TestListForUpdate:
    @pytest.fixture
    async def series(self, store_series):
        return await store_series()

    @pytest.fixture
    async def stored(self, session, lessons, make_lesson, series):
        stored = [
            make_lesson(series_id=series.id, scheduled_start=SCHEDULED_START + n * DAY)
            for n in range(2)
        ]
        await lessons.create_many(stored[::-1])
        await session.commit()
        return stored

    # GIVEN a series with a lesson, an exception and a cancelled lesson, and lessons outside it
    # WHEN the lessons of the series are listed
    # THEN all three are returned by their start, and no other lesson
    async def test_lists_every_lesson_of_the_series_by_start(
        self, lessons, make_lesson, store_series, series, stored
    ):
        cancelled = make_lesson(
            series_id=series.id,
            is_series_exception=True,
            status=LessonStatus.CANCELLED,
            scheduled_start=SCHEDULED_START - DAY,
        )
        await lessons.create(cancelled)
        await lessons.create(make_lesson(scheduled_start=SCHEDULED_START + 5 * DAY))
        await lessons.create(
            make_lesson(
                series_id=(await store_series()).id, scheduled_start=SCHEDULED_START + 6 * DAY
            )
        )

        assert await lessons.list_for_update(series.id) == [cancelled, *stored]

    # GIVEN a lesson that the session has loaded, and that another transaction has renamed since
    # WHEN the lessons of the series are listed
    # THEN the lesson has the new title
    async def test_reads_a_loaded_lesson_again(
        self, session, lessons, other_session, series, stored
    ):
        loaded = await session.get(LessonModel, stored[0].id)
        await session.commit()
        stored[0].title = "Renamed"
        await SqlAlchemyLessonRepository(other_session).update(stored[0])
        await other_session.commit()
        assert loaded.title is None

        assert await lessons.list_for_update(series.id) == stored

    # GIVEN a transaction that has moved the first lesson after the second one and is not committed
    # WHEN the lessons of the series are listed, and the first transaction commits meanwhile
    # THEN the list waits for the commit and is ordered by the new starts
    async def test_orders_the_lessons_by_the_start_after_the_wait(
        self, session, lessons, other_session, series, stored
    ):
        stored[0].scheduled_start += 2 * DAY
        await SqlAlchemyLessonRepository(other_session).update(stored[0])
        listing = asyncio.create_task(lessons.list_for_update(series.id))
        async with asyncio.timeout(10), AsyncSession(session.bind) as observer:
            while not listing.done() and not await observer.scalar(
                sa.text("SELECT count(*) FROM pg_locks WHERE NOT granted")
            ):
                pass
        assert not listing.done()
        await other_session.commit()

        assert await listing == stored[::-1]

    # GIVEN a transaction that has listed the lessons for an update
    # WHEN another transaction lists them for an update or saves a calendar event of a lesson
    # THEN the list is blocked, and the event is saved, because the lock allows new references
    async def test_locks_the_lessons_and_not_their_references(
        self, lessons, other_session, series, stored
    ):
        await lessons.list_for_update(series.id)

        await SqlAlchemyCalendarEventRepository(other_session, CalendarEventModel.lesson_id).save(
            stored[0].id, "calendar"
        )
        with pytest.raises(DBAPIError, match="lock timeout"):
            await SqlAlchemyLessonRepository(other_session).list_for_update(series.id)


class TestListRegularStarts:
    # GIVEN a series with two lessons, an exception and a cancelled lesson, and lessons outside it
    # WHEN the regular starts of the series are listed
    # THEN they are the starts of the two lessons, the earlier one first
    async def test_lists_the_starts_of_the_lessons_that_follow_the_series(
        self, lessons, make_lesson, store_series
    ):
        series, other = await store_series(), await store_series()
        later = make_lesson(series_id=series.id, scheduled_start=SCHEDULED_START + 7 * DAY)
        earlier = make_lesson(series_id=series.id)
        exception = make_lesson(
            series_id=series.id,
            is_series_exception=True,
            scheduled_start=SCHEDULED_START + DAY,
        )
        cancelled = make_lesson(
            series_id=series.id,
            is_series_exception=True,
            status=LessonStatus.CANCELLED,
            scheduled_start=SCHEDULED_START + 2 * DAY,
        )
        of_other_series = make_lesson(series_id=other.id, scheduled_start=SCHEDULED_START + 3 * DAY)
        standalone = make_lesson(scheduled_start=SCHEDULED_START + 4 * DAY)
        await lessons.create_many(
            [later, earlier, exception, cancelled, of_other_series, standalone]
        )

        assert await lessons.list_regular_starts(series.id) == [
            earlier.scheduled_start,
            later.scheduled_start,
        ]
