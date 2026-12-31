from datetime import UTC, date, datetime, time, timedelta
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.scheduling.application.archiving import (
    ArchiveWorkspaceWithLessonsUseCase,
    CountUpcomingLessonsUseCase,
)
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonSeries, LessonTemplate
from lumen.shared.domain.ids import WorkspaceId
from lumen.shared.errors import ResourceNotFoundError

NOW = datetime(2099, 9, 2, tzinfo=UTC)
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def freeze_now(monkeypatch):
    monkeypatch.setattr("lumen.scheduling.application.archiving.utcnow", lambda: NOW)


@pytest.fixture
def make_upcoming(make_lesson, workspace):
    def build(**overrides) -> Lesson:
        return make_lesson(
            **({"workspace_id": workspace.id, "scheduled_start": NOW + DAY} | overrides)
        )

    return build


@pytest.fixture
def make_series(tutor_id):
    def build(workspace_id: WorkspaceId) -> LessonSeries:
        return LessonSeries(
            tutor_id=tutor_id,
            rule=RecurrenceRule(
                weekdays=(Weekday.TU,),
                interval_weeks=1,
                start_time=time(17),
                timezone=ZoneInfo("Europe/Warsaw"),
                first_date=date(2099, 9, 1),
                last_date=date(2099, 9, 22),
            ),
            template=LessonTemplate(workspace_id=workspace_id, duration_minutes=60),
        )

    return build


@pytest.fixture
def charged(make_upcoming) -> list[Lesson]:
    return [
        make_upcoming(status=LessonStatus.COMPLETED),
        make_upcoming(status=LessonStatus.CANCELLED, chargeable=True),
    ]


class TestCountUpcomingLessons:
    @pytest.fixture
    def use_case(self, lesson_repo, get_workspace) -> CountUpcomingLessonsUseCase:
        return CountUpcomingLessonsUseCase(lesson_repo, get_workspace)

    # GIVEN a scheduled, a cancelled and two charged lessons of a class that have not started
    # WHEN the tutor asks how many lessons the archive deletes
    # THEN the charged ones are not counted
    async def test_counts_the_lessons_that_are_not_charged(
        self, use_case, lesson_repo, tutor_id, workspace, make_upcoming, charged
    ):
        lesson_repo.list_upcoming.return_value = [
            make_upcoming(),
            make_upcoming(status=LessonStatus.CANCELLED),
            *charged,
        ]

        assert await use_case(tutor_id, workspace.id) == 2
        lesson_repo.list_upcoming.assert_awaited_once_with(tutor_id, workspace.id, NOW)

    # GIVEN a class that the tutor does not have
    # WHEN the tutor asks how many lessons the archive deletes
    # THEN the class is reported as not found, and no lesson is read
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, lesson_repo, get_workspace, tutor_id, workspace
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, workspace.id)

        lesson_repo.list_upcoming.assert_not_awaited()


class TestArchiveWorkspaceWithLessons:
    @pytest.fixture
    def archive_workspace(self) -> AsyncMock:
        return AsyncMock()

    @pytest.fixture
    def use_case(
        self, lesson_repo, series_repo, calendar_queue, archive_workspace
    ) -> ArchiveWorkspaceWithLessonsUseCase:
        lesson_repo.list_upcoming.return_value = []
        series_repo.list_upcoming_for_update.return_value = []
        return ArchiveWorkspaceWithLessonsUseCase(
            lesson_repo, series_repo, calendar_queue, archive_workspace
        )

    @pytest.fixture
    def steps(self, lesson_repo, series_repo, calendar_queue, archive_workspace) -> Mock:
        order = Mock()
        order.attach_mock(series_repo.list_upcoming_for_update, "lock_series")
        order.attach_mock(lesson_repo.list_upcoming, "lock_lessons")
        order.attach_mock(lesson_repo.delete_many, "delete_lessons")
        order.attach_mock(series_repo.update, "update_series")
        order.attach_mock(series_repo.delete_if_empty, "delete_if_empty")
        order.attach_mock(calendar_queue.enqueue, "queue")
        order.attach_mock(archive_workspace, "archive")
        return order

    # GIVEN a class with a lesson of its series, an exception, a lone lesson and charged ones
    # WHEN the tutor archives it
    # THEN the series is locked first, the uncharged go, and the archive with its commit is last
    async def test_deletes_the_lessons_and_archives_in_order(
        self,
        use_case,
        steps,
        lesson_repo,
        series_repo,
        tutor_id,
        workspace,
        make_series,
        make_upcoming,
        charged,
    ):
        series = make_series(workspace.id)
        regular = make_upcoming(series_id=series.id)
        exception = make_upcoming(series_id=series.id, is_series_exception=True)
        lone = make_upcoming(status=LessonStatus.CANCELLED)
        series_repo.list_upcoming_for_update.return_value = [series]
        lesson_repo.list_upcoming.return_value = [regular, exception, lone, *charged]

        await use_case(tutor_id, workspace.id)

        assert steps.mock_calls == [
            call.lock_series(tutor_id, workspace.id, NOW),
            call.lock_lessons(tutor_id, workspace.id, NOW, for_update=True),
            call.delete_lessons([regular.id, exception.id, lone.id]),
            call.update_series(series),
            call.delete_if_empty(series.id),
            call.queue(tutor_id, lesson_ids=[exception.id, lone.id], series_ids=[series.id]),
            call.archive(tutor_id, workspace.id),
        ]
        assert series.rule.last_date == date(2099, 9, 1)

    # GIVEN a series of another class with one lesson in the archived class
    # WHEN the tutor archives the class
    # THEN the series goes on, and it is deleted only if it has no lessons left
    async def test_leaves_the_series_of_another_workspace_alone(
        self,
        use_case,
        lesson_repo,
        series_repo,
        calendar_queue,
        tutor_id,
        workspace,
        make_series,
        make_upcoming,
    ):
        series = make_series(WorkspaceId(uuid4()))
        exception = make_upcoming(series_id=series.id, is_series_exception=True)
        series_repo.list_upcoming_for_update.return_value = [series]
        lesson_repo.list_upcoming.return_value = [exception]

        await use_case(tutor_id, workspace.id)

        assert series.rule.last_date == date(2099, 9, 22)
        series_repo.update.assert_not_awaited()
        series_repo.delete_if_empty.assert_awaited_once_with(series.id)
        calendar_queue.enqueue.assert_awaited_once_with(
            tutor_id, lesson_ids=[exception.id], series_ids=[series.id]
        )

    # GIVEN a series with a lesson that was completed ahead of time
    # WHEN the tutor archives the class
    # THEN the lesson stays, and the series ends on its date
    async def test_ends_the_series_on_a_charged_lesson(
        self, use_case, lesson_repo, series_repo, tutor_id, workspace, make_series
    ):
        series = make_series(workspace.id)
        lessons = series.lessons()[1:]
        lessons[1].change_status(LessonStatus.COMPLETED)
        series_repo.list_upcoming_for_update.return_value = [series]
        lesson_repo.list_upcoming.return_value = lessons

        await use_case(tutor_id, workspace.id)

        lesson_repo.delete_many.assert_awaited_once_with([lessons[0].id, lessons[2].id])
        assert series.rule.last_date == date(2099, 9, 15)
