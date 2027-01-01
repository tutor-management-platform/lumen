from datetime import UTC, date, datetime, time
from decimal import Decimal
from functools import partial
from unittest.mock import AsyncMock, Mock, call, sentinel
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.identity.domain.user import TutorProfile
from lumen.scheduling.application.lessons import UpdateLessonCommand
from lumen.scheduling.application.series import (
    CreateLessonSeriesCommand,
    CreateLessonSeriesUseCase,
    DeleteFollowingLessonsUseCase,
    DeleteLessonSeriesUseCase,
    GetLessonSeriesUseCase,
    ListLessonSeriesUseCase,
    UpdateFollowingLessonsUseCase,
    UpdateLessonSeriesCommand,
    UpdateLessonSeriesUseCase,
)
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.scheduling.domain.recurrence import RecurrenceRule, Weekday
from lumen.scheduling.domain.series import LessonSeries, LessonTemplate, SeriesChange
from lumen.shared.domain.ids import LessonSeriesId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import (
    InvalidInputError,
    InvalidStateError,
    ResourceConflictError,
    ResourceNotFoundError,
    ScheduleConflict,
    ScheduleConflictError,
)

STARTS = [
    datetime(2027, 3, 16, 18, tzinfo=UTC),
    datetime(2027, 3, 23, 18, tzinfo=UTC),
    datetime(2027, 3, 30, 17, tzinfo=UTC),
]
PRICE = Money(amount=Decimal("150.00"), currency="PLN")
WORKSPACE_PRICE = Money(amount=Decimal("90.00"), currency="PLN")
DEFAULT_PRICE = Money(amount=Decimal("120.00"), currency="PLN")


def saved(series_repo, lesson_repo) -> tuple[LessonSeries, list[Lesson]]:
    return series_repo.create.await_args.args[0], lesson_repo.create_many.await_args.args[0]


class TestCreateLessonSeries:
    @pytest.fixture
    def lesson_repo(self, lesson_repo) -> AsyncMock:
        lesson_repo.find_conflicts.return_value = []
        return lesson_repo

    @pytest.fixture
    def get_profile(self, tutor_id) -> AsyncMock:
        return AsyncMock(
            return_value=TutorProfile(user_id=tutor_id, default_lesson_price=DEFAULT_PRICE)
        )

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, series_repo, calendar_queue, get_user, get_workspace, get_profile
    ) -> CreateLessonSeriesUseCase:
        return CreateLessonSeriesUseCase(
            uow, lesson_repo, series_repo, calendar_queue, get_user, get_workspace, get_profile
        )

    @pytest.fixture
    def command(self) -> CreateLessonSeriesCommand:
        return CreateLessonSeriesCommand(
            weekdays=(Weekday.TU,),
            interval_weeks=1,
            start_time=time(18),
            first_date=date(2027, 3, 16),
            end=3,
            duration_minutes=60,
        )

    @pytest.fixture
    def assert_nothing_saved(self, uow, lesson_repo, series_repo, calendar_queue):
        def check() -> None:
            series_repo.create.assert_not_awaited()
            lesson_repo.create_many.assert_not_awaited()
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

        return check

    # GIVEN a tutor in Lisbon and a weekly series at 18:00 that crosses the change to summer time
    # WHEN the tutor creates it
    # THEN every lesson belongs to the series and starts at 18:00 in Lisbon, written in UTC
    async def test_writes_the_lessons_in_the_timezone_of_the_tutor(
        self, use_case, lesson_repo, series_repo, get_user, tutor_id, command
    ):
        await use_case(tutor_id, command, skip_conflicts=False)

        series, lessons = saved(series_repo, lesson_repo)
        get_user.assert_awaited_once_with(tutor_id)
        assert [lesson.scheduled_start.isoformat() for lesson in lessons] == [
            start.isoformat() for start in STARTS
        ]
        assert {lesson.series_id for lesson in lessons} == {series.id}
        assert {item.tutor_id for item in [series, *lessons]} == {tutor_id}
        lesson_repo.find_conflicts.assert_awaited_once_with(lessons)

    # GIVEN a class, a title, a description, a duration and a link
    # WHEN the tutor creates a series with them
    # THEN the series and each of its lessons have all of them
    async def test_copies_the_fields_to_the_series_and_its_lessons(
        self, use_case, lesson_repo, series_repo, tutor_id, workspace, command
    ):
        fields = {
            "workspace_id": workspace.id,
            "title": "Past simple",
            "description": "Bring the workbook",
            "meeting_url": "https://meet.google.com/abc-mnop-xyz",
            "duration_minutes": 45,
        }

        await use_case(tutor_id, command.model_copy(update=fields), skip_conflicts=False)

        series, lessons = saved(series_repo, lesson_repo)
        assert len(lessons) == 3
        for item in [series.template, *lessons]:
            assert item.model_dump(include=set(fields)) == fields

    # GIVEN an empty link
    # WHEN the tutor creates a series with it
    # THEN the series and its lessons have no link
    async def test_stores_an_empty_link_as_no_link(
        self, use_case, lesson_repo, series_repo, tutor_id, command
    ):
        await use_case(
            tutor_id,
            command.model_copy(update={"meeting_url": ""}),
            skip_conflicts=False,
        )

        series, lessons = saved(series_repo, lesson_repo)
        for item in [series.template, *lessons]:
            assert item.meeting_url is None

    # GIVEN a price in the profile, and in some cases also in the class and in the request
    # WHEN the tutor creates a series
    # THEN the request wins over the class, and the class wins over the profile
    @pytest.mark.parametrize(
        ("explicit", "workspace_price", "expected"),
        [
            (PRICE, WORKSPACE_PRICE, PRICE),
            (None, WORKSPACE_PRICE, WORKSPACE_PRICE),
            (None, None, DEFAULT_PRICE),
        ],
        ids=["request", "workspace", "profile"],
    )
    async def test_picks_the_price_of_the_series_and_its_lessons(
        self,
        use_case,
        lesson_repo,
        series_repo,
        get_workspace,
        tutor_id,
        workspace,
        command,
        explicit,
        workspace_price,
        expected,
    ):
        get_workspace.return_value = workspace.model_copy(update={"lesson_price": workspace_price})

        await use_case(
            tutor_id,
            command.model_copy(update={"workspace_id": workspace.id, "price": explicit}),
            skip_conflicts=False,
        )

        series, lessons = saved(series_repo, lesson_repo)
        assert [item.price for item in [series.template, *lessons]] == [expected] * 4

    # GIVEN a series without conflicts
    # WHEN the tutor creates it
    # THEN the series goes before its lessons, only the series is queued, and the commit is last
    async def test_queues_the_series_between_the_writes_and_the_commit(
        self, use_case, uow, lesson_repo, series_repo, calendar_queue, tutor_id, command
    ):
        order = Mock()
        order.attach_mock(series_repo.create, "create_series")
        order.attach_mock(lesson_repo.create_many, "create_lessons")
        order.attach_mock(calendar_queue.enqueue, "queue")
        order.attach_mock(series_repo.get_for_tutor, "read_summary")
        order.attach_mock(uow.commit, "commit")

        summary = await use_case(tutor_id, command, skip_conflicts=False)

        assert [name for name, *_ in order.mock_calls] == [
            "create_series",
            "create_lessons",
            "queue",
            "read_summary",
            "commit",
        ]
        series, _ = saved(series_repo, lesson_repo)
        calendar_queue.enqueue.assert_awaited_once_with(
            tutor_id, lesson_ids=[], series_ids=[series.id]
        )
        series_repo.get_for_tutor.assert_awaited_once_with(tutor_id, series.id)
        assert summary is sentinel.summary

    # GIVEN a class that the tutor does not have
    # WHEN the tutor creates a series in it
    # THEN the class is reported as not found, and nothing is saved
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, get_workspace, tutor_id, workspace, command, assert_nothing_saved
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id,
                command.model_copy(update={"workspace_id": workspace.id}),
                skip_conflicts=True,
            )

        get_workspace.assert_awaited_once_with(tutor_id, workspace.id)
        assert_nothing_saved()

    # GIVEN an archived class
    # WHEN the tutor creates a series in it
    # THEN the request is refused, and nothing is saved
    async def test_rejects_an_archived_workspace(
        self, use_case, tutor_id, workspace, command, assert_nothing_saved
    ):
        workspace.archive()

        with pytest.raises(InvalidStateError, match="Workspace is archived"):
            await use_case(
                tutor_id,
                command.model_copy(update={"workspace_id": workspace.id}),
                skip_conflicts=True,
            )

        assert_nothing_saved()

    # GIVEN an end before the first date, one later than 52 weeks, or a count of zero
    # WHEN the tutor creates a series with it
    # THEN the end is refused, and nothing is saved
    @pytest.mark.parametrize(
        "end",
        [date(2027, 3, 15), date(2028, 3, 15), 0],
        ids=["before-the-first-date", "after-52-weeks", "no-lessons"],
    )
    async def test_rejects_an_end_that_breaks_the_rule(
        self, use_case, tutor_id, command, assert_nothing_saved, end
    ):
        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, command.model_copy(update={"end": end}), skip_conflicts=True)

        assert_nothing_saved()

    class TestConflicts:
        # GIVEN one date of the series that is taken by another lesson
        # WHEN the tutor creates the series without the permission to skip dates
        # THEN the conflict is reported, and nothing is saved
        async def test_reports_a_taken_date(
            self, use_case, lesson_repo, tutor_id, command, assert_nothing_saved
        ):
            conflicts = [ScheduleConflict(STARTS[1], uuid4())]
            lesson_repo.find_conflicts.return_value = conflicts

            with pytest.raises(ScheduleConflictError) as error:
                await use_case(tutor_id, command, skip_conflicts=False)

            assert error.value.conflicts == conflicts
            assert_nothing_saved()

        # GIVEN one date of the series that is taken by another lesson
        # WHEN the tutor creates the series and lets it skip dates
        # THEN only the free dates are saved, and the rule still has all of them
        async def test_leaves_out_a_taken_date(
            self, use_case, uow, lesson_repo, series_repo, tutor_id, command
        ):
            lesson_repo.find_conflicts.return_value = [ScheduleConflict(STARTS[1], uuid4())]

            await use_case(tutor_id, command, skip_conflicts=True)

            series, lessons = saved(series_repo, lesson_repo)
            assert [lesson.scheduled_start for lesson in lessons] == [STARTS[0], STARTS[2]]
            assert series.rule.starts == STARTS
            uow.commit.assert_awaited_once()

        # GIVEN a series whose dates are all taken by other lessons
        # WHEN the tutor creates it and lets it skip dates
        # THEN all the conflicts are reported, and nothing is saved
        async def test_reports_a_series_without_a_free_date(
            self, use_case, lesson_repo, tutor_id, command, assert_nothing_saved
        ):
            conflicts = [ScheduleConflict(start, uuid4()) for start in STARTS]
            lesson_repo.find_conflicts.return_value = conflicts

            with pytest.raises(ScheduleConflictError) as error:
                await use_case(tutor_id, command, skip_conflicts=True)

            assert error.value.conflicts == conflicts
            assert_nothing_saved()

        # GIVEN a date that another request takes after the check
        # WHEN the lessons are written
        # THEN the conflict from the database reaches the caller, with no message and no commit
        @pytest.mark.parametrize("skip_conflicts", [False, True])
        async def test_reports_a_date_taken_after_the_check(
            self, use_case, uow, lesson_repo, calendar_queue, tutor_id, command, skip_conflicts
        ):
            error = ScheduleConflictError([ScheduleConflict(STARTS[1], uuid4())])
            lesson_repo.create_many.side_effect = error

            with pytest.raises(ScheduleConflictError) as raised:
                await use_case(tutor_id, command, skip_conflicts=skip_conflicts)

            assert raised.value is error
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()


class TestGetLessonSeries:
    # GIVEN a series of the tutor
    # WHEN the tutor opens it
    # THEN it is looked up together with its owner, and its summary is returned
    async def test_reads_the_series_of_the_tutor(self, series_repo, tutor_id):
        series_id = LessonSeriesId(uuid4())

        summary = await GetLessonSeriesUseCase(series_repo)(tutor_id, series_id)

        assert summary is sentinel.summary
        series_repo.get_for_tutor.assert_awaited_once_with(tutor_id, series_id)


class TestListLessonSeries:
    # GIVEN series of the tutor
    # WHEN the tutor opens the list
    # THEN the summaries of this tutor are returned
    async def test_lists_the_series_of_the_tutor(self, series_repo, tutor_id):
        series_repo.list_for_tutor.return_value = [sentinel.summary]

        assert await ListLessonSeriesUseCase(series_repo)(tutor_id) == [sentinel.summary]
        series_repo.list_for_tutor.assert_awaited_once_with(tutor_id)


@pytest.fixture
def series(tutor_id, workspace) -> LessonSeries:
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
        template=LessonTemplate(
            workspace_id=workspace.id,
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.google.com/abc-mnop-xyz",
            duration_minutes=60,
            price=PRICE,
        ),
    )


@pytest.fixture
def lessons(series) -> list[Lesson]:
    return series.lessons()


@pytest.fixture
def locked(lesson_repo, series_repo, series, lessons) -> None:
    lesson_repo.get_for_tutor.return_value = lessons[1].model_copy()
    lesson_repo.list_for_update.return_value = lessons
    lesson_repo.find_conflicts.return_value = []
    series_repo.get_for_update.return_value = series


@pytest.fixture
def writes(uow, lesson_repo, series_repo, calendar_queue) -> Mock:
    order = Mock()
    order.attach_mock(series_repo.create, "create_series")
    order.attach_mock(series_repo.update, "update_series")
    order.attach_mock(series_repo.delete_if_empty, "delete_if_empty")
    order.attach_mock(series_repo.get_for_tutor, "read_summary")
    for method in (
        "move_to_series",
        "detach_from_series",
        "delete_many",
        "update",
        "find_conflicts",
        "update_many",
        "create_many",
    ):
        order.attach_mock(getattr(lesson_repo, method), method)
    order.attach_mock(calendar_queue.enqueue, "queue")
    order.attach_mock(uow.commit, "commit")
    return order


@pytest.fixture
def install_change(monkeypatch):
    def install(method_name: str, **overrides) -> Mock:
        defaults = {
            "earlier_series": None,
            "earlier_lesson_ids": [],
            "updated_lessons": [],
            "created_lessons": [],
            "deleted_lesson_ids": [],
        }
        method = Mock(return_value=SeriesChange(**(defaults | overrides)))
        monkeypatch.setattr(LessonSeries, method_name, method)
        return method

    return install


@pytest.fixture
def freeze_now(monkeypatch):
    def freeze(now: datetime) -> None:
        monkeypatch.setattr("lumen.scheduling.application.series.utcnow", lambda: now)

    return freeze


@pytest.mark.usefixtures("locked")
class TestUpdateLessonSeries:
    @pytest.fixture
    def change(self, install_change):
        return partial(install_change, "change")

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, series_repo, calendar_queue, get_workspace
    ) -> UpdateLessonSeriesUseCase:
        return UpdateLessonSeriesUseCase(
            uow, lesson_repo, series_repo, calendar_queue, get_workspace
        )

    # GIVEN a series with every field filled
    # WHEN the tutor updates it without a single field
    # THEN the domain gets all the lessons, the current time and the values of the series
    async def test_keeps_the_values_of_the_series(
        self, use_case, change, freeze_now, tutor_id, series, lessons
    ):
        now = datetime(2099, 9, 2, tzinfo=UTC)
        freeze_now(now)
        method = change(updated_lessons=lessons[1:])

        await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=False)

        method.assert_called_once_with(
            lessons,
            now,
            weekdays=(Weekday.TU,),
            interval_weeks=1,
            start_time=time(17),
            last_date=date(2099, 9, 22),
            template=series.template,
        )

    # GIVEN a series with every field filled
    # WHEN the tutor sends a new value for each field, or null for the optional ones
    # THEN the domain gets what was sent
    @pytest.mark.parametrize(
        "sent",
        [
            {
                "weekdays": (Weekday.MO, Weekday.TH),
                "interval_weeks": 2,
                "start_time": time(18, 30),
                "end_date": date(2099, 12, 1),
                "workspace_id": WorkspaceId(uuid4()),
                "title": "Present perfect",
                "description": "No homework",
                "meeting_url": "https://meet.lumen.io/abc",
                "duration_minutes": 90,
                "price": DEFAULT_PRICE,
            },
            {
                "workspace_id": None,
                "title": None,
                "description": None,
                "meeting_url": None,
                "price": None,
            },
        ],
        ids=["values", "nulls"],
    )
    async def test_passes_the_sent_values(self, use_case, change, tutor_id, series, lessons, sent):
        method = change(updated_lessons=lessons)

        await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(**sent), skip_conflicts=False)

        passed = method.call_args.kwargs
        passed["end_date"] = passed.pop("last_date")
        passed |= dict(passed.pop("template"))
        assert {name: passed[name] for name in sent} == sent

    # GIVEN a change that splits the series and deletes, updates and creates lessons
    # WHEN the tutor updates the series
    # THEN the deletions go before the conflict check, and only both series are queued
    async def test_writes_a_split_in_order(
        self, use_case, writes, change, tutor_id, series, lessons
    ):
        earlier = series.model_copy(update={"id": LessonSeriesId(uuid4())})
        change(
            earlier_series=earlier,
            earlier_lesson_ids=[lessons[0].id],
            updated_lessons=[lessons[1]],
            created_lessons=[lessons[2]],
            deleted_lesson_ids=[lessons[3].id],
        )

        summary = await use_case(
            tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=False
        )

        assert writes.mock_calls == [
            call.create_series(earlier),
            call.move_to_series([lessons[0].id], earlier.id),
            call.update_series(series),
            call.delete_many([lessons[3].id]),
            call.find_conflicts(lessons[1:3]),
            call.delete_many([]),
            call.update_many([lessons[1]]),
            call.create_many([lessons[2]]),
            call.queue(tutor_id, lesson_ids=[], series_ids=[series.id, earlier.id]),
            call.read_summary(tutor_id, series.id),
            call.commit(),
        ]
        assert summary is sentinel.summary

    # GIVEN a change that touches no lesson, like a new title of a finished series
    # WHEN the tutor updates the series
    # THEN only the row of the series is written, and the series is queued
    async def test_writes_a_change_without_lessons(
        self, use_case, writes, change, tutor_id, series
    ):
        change()

        await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=False)

        assert writes.mock_calls == [
            call.update_series(series),
            call.delete_many([]),
            call.find_conflicts([]),
            call.delete_many([]),
            call.queue(tutor_id, lesson_ids=[], series_ids=[series.id]),
            call.read_summary(tutor_id, series.id),
            call.commit(),
        ]

    # GIVEN a class that the tutor does not have
    # WHEN the tutor moves the series to it
    # THEN the class is reported as not found, and nothing is written
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, writes, get_workspace, tutor_id, series, workspace
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id,
                series.id,
                UpdateLessonSeriesCommand(workspace_id=workspace.id),
                skip_conflicts=False,
            )

        get_workspace.assert_awaited_once_with(tutor_id, workspace.id)
        assert writes.mock_calls == []

    # GIVEN a series of an archived class, or one that the tutor moves to it
    # WHEN the tutor updates the series
    # THEN the request is refused, and nothing is written
    @pytest.mark.parametrize("moves_in", [False, True], ids=["extend", "move-in"])
    async def test_rejects_an_archived_workspace(
        self, use_case, writes, tutor_id, series, workspace, moves_in
    ):
        workspace.archive()
        command = UpdateLessonSeriesCommand(end_date=date(2099, 12, 1))
        if moves_in:
            series.template = series.template.model_copy(update={"workspace_id": None})
            command = UpdateLessonSeriesCommand(workspace_id=workspace.id)

        with pytest.raises(InvalidStateError, match="Workspace is archived"):
            await use_case(tutor_id, series.id, command, skip_conflicts=False)

        assert writes.mock_calls == []

    # GIVEN a series of an archived class
    # WHEN the tutor takes the series out of the class
    # THEN the change is saved
    async def test_lets_a_series_out_of_an_archived_workspace(
        self, use_case, uow, change, tutor_id, series, lessons, workspace
    ):
        workspace.archive()
        change(updated_lessons=lessons)

        await use_case(
            tutor_id, series.id, UpdateLessonSeriesCommand(workspace_id=None), skip_conflicts=False
        )

        uow.commit.assert_awaited_once()

    # GIVEN a change that the domain refuses
    # WHEN the tutor updates the series
    # THEN the error reaches the caller, and nothing is written
    async def test_writes_nothing_when_the_domain_refuses(
        self, use_case, writes, change, tutor_id, series
    ):
        change().side_effect = InvalidInputError("Refused")

        with pytest.raises(InvalidInputError, match="Refused"):
            await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=True)

        assert writes.mock_calls == []

    # GIVEN an updated and a created lesson on dates that are taken by other lessons
    # WHEN the tutor updates the series without the permission to skip dates
    # THEN both conflicts are reported, no lesson is written or queued, and there is no commit
    async def test_reports_every_taken_date(
        self, use_case, uow, lesson_repo, calendar_queue, change, tutor_id, series, lessons
    ):
        conflicts = [ScheduleConflict(lesson.scheduled_start, uuid4()) for lesson in lessons[1:3]]
        lesson_repo.find_conflicts.return_value = conflicts
        change(updated_lessons=lessons[:2], created_lessons=lessons[2:])

        with pytest.raises(ScheduleConflictError) as error:
            await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=False)

        assert error.value.conflicts == conflicts
        lesson_repo.update_many.assert_not_awaited()
        lesson_repo.create_many.assert_not_awaited()
        calendar_queue.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a change where only one created lesson is on a free date
    # WHEN the tutor updates the series and lets it skip dates
    # THEN the taken updated lesson is deleted but not queued, and only the free one is created
    async def test_leaves_out_the_taken_dates(
        self, use_case, writes, lesson_repo, change, tutor_id, series, lessons
    ):
        lesson_repo.find_conflicts.return_value = [
            ScheduleConflict(lesson.scheduled_start, uuid4()) for lesson in lessons[:2]
        ]
        change(updated_lessons=[lessons[0]], created_lessons=lessons[1:3])

        await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=True)

        assert writes.mock_calls == [
            call.update_series(series),
            call.delete_many([]),
            call.find_conflicts(lessons[:3]),
            call.delete_many([lessons[0].id]),
            call.create_many([lessons[2]]),
            call.queue(tutor_id, lesson_ids=[], series_ids=[series.id]),
            call.read_summary(tutor_id, series.id),
            call.commit(),
        ]


@pytest.mark.usefixtures("locked")
class TestDeleteLessonSeries:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, series_repo, calendar_queue) -> DeleteLessonSeriesUseCase:
        return DeleteLessonSeriesUseCase(uow, lesson_repo, series_repo, calendar_queue)

    # GIVEN a changed lesson that starts now, and later a changed, a cancelled and a regular one
    # WHEN the tutor deletes the series with its lessons
    # THEN the later ones are deleted, and the series, the changed and the cancelled one are queued
    async def test_deletes_the_upcoming_lessons(
        self, use_case, writes, freeze_now, tutor_id, series, lessons
    ):
        freeze_now(lessons[0].scheduled_start)
        lessons[0].is_series_exception = True
        lessons[1].is_series_exception = True
        lessons[2].change_status(LessonStatus.CANCELLED)

        await use_case(tutor_id, series.id, keep_lessons=False)

        assert writes.mock_calls == [
            call.delete_many([lesson.id for lesson in lessons[1:]]),
            call.detach_from_series([lessons[0].id]),
            call.delete_if_empty(series.id),
            call.queue(tutor_id, lesson_ids=[lessons[1].id, lessons[2].id], series_ids=[series.id]),
            call.commit(),
        ]

    # GIVEN upcoming lessons: one cancelled with payment, one completed ahead of time, two regular
    # WHEN the tutor deletes the series with its lessons
    # THEN only the regular ones are deleted, the charged ones leave the series and are queued
    async def test_keeps_the_charged_lessons(self, use_case, writes, tutor_id, series, lessons):
        lessons[1].change_status(LessonStatus.CANCELLED, chargeable=True)
        lessons[2].change_status(LessonStatus.COMPLETED)
        charged_ids = [lessons[1].id, lessons[2].id]

        await use_case(tutor_id, series.id, keep_lessons=False)

        assert writes.mock_calls == [
            call.delete_many([lessons[0].id, lessons[3].id]),
            call.detach_from_series(charged_ids),
            call.delete_if_empty(series.id),
            call.queue(tutor_id, lesson_ids=charged_ids, series_ids=[series.id]),
            call.commit(),
        ]

    # GIVEN a lesson that starts right now, and later a changed one and two regular ones
    # WHEN the tutor deletes the series and keeps its lessons
    # THEN no lesson is deleted, all leave the series, and it is queued with the later ones
    async def test_keeps_the_lessons(self, use_case, writes, freeze_now, tutor_id, series, lessons):
        freeze_now(lessons[0].scheduled_start)
        lessons[1].is_series_exception = True

        await use_case(tutor_id, series.id, keep_lessons=True)

        assert writes.mock_calls == [
            call.delete_many([]),
            call.detach_from_series([lesson.id for lesson in lessons]),
            call.delete_if_empty(series.id),
            call.queue(
                tutor_id,
                lesson_ids=[lesson.id for lesson in lessons[1:]],
                series_ids=[series.id],
            ),
            call.commit(),
        ]


@pytest.mark.usefixtures("locked")
class TestLockWholeSeries:
    @pytest.fixture(params=["update", "delete"])
    def run(
        self,
        request,
        uow,
        lesson_repo,
        series_repo,
        calendar_queue,
        get_workspace,
        install_change,
        tutor_id,
        series,
    ):
        async def update() -> None:
            install_change("change")
            use_case = UpdateLessonSeriesUseCase(
                uow, lesson_repo, series_repo, calendar_queue, get_workspace
            )
            await use_case(tutor_id, series.id, UpdateLessonSeriesCommand(), skip_conflicts=True)

        async def delete() -> None:
            use_case = DeleteLessonSeriesUseCase(uow, lesson_repo, series_repo, calendar_queue)
            await use_case(tutor_id, series.id, keep_lessons=False)

        return {"update": update, "delete": delete}[request.param]

    # GIVEN a series of the tutor
    # WHEN the tutor updates or deletes it
    # THEN the series is locked first, then its lessons, and only then something is written
    async def test_locks_the_series_before_its_lessons(
        self, run, writes, lesson_repo, series_repo, tutor_id, series
    ):
        writes.attach_mock(series_repo.get_for_update, "lock_series")
        writes.attach_mock(lesson_repo.list_for_update, "lock_lessons")

        await run()

        assert writes.mock_calls[:2] == [
            call.lock_series(tutor_id, series.id),
            call.lock_lessons(series.id),
        ]

    # GIVEN a series that the tutor does not have
    # WHEN the tutor updates or deletes it
    # THEN the series is reported as not found, and no lesson is locked or written
    async def test_stops_when_the_tutor_has_no_such_series(
        self, run, writes, lesson_repo, series_repo, series
    ):
        series_repo.get_for_update.side_effect = ResourceNotFoundError("Lesson series", series.id)

        with pytest.raises(ResourceNotFoundError):
            await run()

        lesson_repo.list_for_update.assert_not_awaited()
        assert writes.mock_calls == []


@pytest.mark.usefixtures("locked")
class TestUpdateFollowingLessons:
    @pytest.fixture
    def change_following(self, install_change):
        return partial(install_change, "change_following")

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, series_repo, calendar_queue, get_workspace
    ) -> UpdateFollowingLessonsUseCase:
        return UpdateFollowingLessonsUseCase(
            uow, lesson_repo, series_repo, calendar_queue, get_workspace
        )

    @pytest.fixture
    def exception(self, lessons) -> Lesson:
        lessons[1].is_series_exception = True
        lessons[1].title = "Exam"
        return lessons[1]

    # GIVEN a series with every field filled, and a lesson with an older title
    # WHEN the tutor updates the following lessons without a single field
    # THEN the domain gets the values of the series and the start of the lesson
    async def test_keeps_the_values_of_the_series(
        self, use_case, series_repo, change_following, tutor_id, series, lessons
    ):
        lessons[1].title = "Old title"
        method = change_following(updated_lessons=lessons[1:])

        await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=False)

        series_repo.get_for_update.assert_awaited_once_with(tutor_id, series.id)
        assert method.call_args.args[:2] == (lessons[1], lessons)
        assert method.call_args.kwargs == {
            "scheduled_start": lessons[1].scheduled_start,
            "template": series.template,
        }

    # GIVEN a series with every field filled
    # WHEN the tutor sends a new value, or null for an optional field, to the following lessons
    # THEN the domain gets what was sent
    @pytest.mark.parametrize(
        "sent",
        [
            {
                "scheduled_start": datetime(2099, 9, 9, 15, tzinfo=UTC),
                "workspace_id": WorkspaceId(uuid4()),
                "title": "Present perfect",
                "description": "No homework",
                "meeting_url": "https://meet.lumen.io/abc",
                "duration_minutes": 90,
                "price": DEFAULT_PRICE,
            },
            {
                "workspace_id": None,
                "title": None,
                "description": None,
                "meeting_url": None,
                "price": None,
            },
        ],
        ids=["values", "nulls"],
    )
    async def test_passes_the_sent_values(
        self, use_case, change_following, tutor_id, lessons, sent
    ):
        method = change_following(updated_lessons=lessons[1:])

        await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(**sent), skip_conflicts=False)

        passed = method.call_args.kwargs
        passed |= dict(passed.pop("template"))
        assert {name: passed[name] for name in sent} == sent

    # GIVEN a change that splits the series, deletes lessons and updates them
    # WHEN the tutor updates the following lessons
    # THEN the deletions go before the conflict check, and only both series are queued
    async def test_writes_a_split_in_order(
        self, use_case, writes, change_following, tutor_id, series, lessons
    ):
        earlier = series.model_copy(update={"id": LessonSeriesId(uuid4())})
        change_following(
            earlier_series=earlier,
            earlier_lesson_ids=[lessons[0].id],
            updated_lessons=lessons[1:3],
            deleted_lesson_ids=[lessons[3].id],
        )

        await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=False)

        assert writes.mock_calls == [
            call.create_series(earlier),
            call.move_to_series([lessons[0].id], earlier.id),
            call.update_series(series),
            call.delete_many([lessons[3].id]),
            call.find_conflicts(lessons[1:3]),
            call.delete_many([]),
            call.update_many(lessons[1:3]),
            call.queue(tutor_id, lesson_ids=[], series_ids=[series.id, earlier.id]),
            call.commit(),
        ]

    # GIVEN a change that only updates lessons, and the opened one is not the earliest of them
    # WHEN the tutor updates the following lessons
    # THEN no lesson is deleted, moved or queued, and the opened one is returned
    async def test_answers_the_opened_lesson(
        self, use_case, writes, change_following, tutor_id, series, lessons
    ):
        change_following(updated_lessons=lessons)

        answer = await use_case(
            tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=False
        )

        assert writes.mock_calls == [
            call.update_series(series),
            call.delete_many([]),
            call.find_conflicts(lessons),
            call.delete_many([]),
            call.update_many(lessons),
            call.queue(tutor_id, lesson_ids=[], series_ids=[series.id]),
            call.commit(),
        ]
        assert answer is lessons[1]

    # GIVEN a started lesson, and a change of the lessons after it that is not in time order
    # WHEN the tutor updates the following lessons
    # THEN the earliest changed lesson is returned
    async def test_answers_the_earliest_lesson_when_the_opened_one_stays(
        self, use_case, change_following, tutor_id, lessons
    ):
        change_following(updated_lessons=[lessons[2], lessons[1], lessons[3]])

        answer = await use_case(
            tutor_id, lessons[0].id, UpdateLessonCommand(), skip_conflicts=False
        )

        assert answer is lessons[1]

    # GIVEN a class that the tutor does not have
    # WHEN the tutor moves the following lessons to it
    # THEN the class is reported as not found, and nothing is written
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, writes, get_workspace, tutor_id, lessons, workspace
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id,
                lessons[1].id,
                UpdateLessonCommand(workspace_id=workspace.id),
                skip_conflicts=False,
            )

        get_workspace.assert_awaited_once_with(tutor_id, workspace.id)
        assert writes.mock_calls == []

    # GIVEN a series of an archived class, or one that the tutor moves to it
    # WHEN the tutor updates the following lessons
    # THEN the request is refused, and nothing is written
    @pytest.mark.parametrize("moves_in", [False, True], ids=["stay", "move-in"])
    async def test_rejects_an_archived_workspace(
        self, use_case, writes, tutor_id, series, lessons, workspace, moves_in
    ):
        workspace.archive()
        command = UpdateLessonCommand(title="Present perfect")
        if moves_in:
            series.template = series.template.model_copy(update={"workspace_id": None})
            command = UpdateLessonCommand(workspace_id=workspace.id)

        with pytest.raises(InvalidStateError, match="Workspace is archived"):
            await use_case(tutor_id, lessons[1].id, command, skip_conflicts=False)

        assert writes.mock_calls == []

    # GIVEN a change that the domain refuses
    # WHEN the tutor updates the following lessons
    # THEN the error reaches the caller, and nothing is written
    async def test_writes_nothing_when_the_domain_refuses(
        self, use_case, writes, change_following, tutor_id, lessons
    ):
        change_following().side_effect = InvalidInputError("Refused")

        with pytest.raises(InvalidInputError, match="Refused"):
            await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=True)

        assert writes.mock_calls == []

    class TestException:
        # GIVEN the last lesson ahead of a series of an archived class, moved to an active class
        # WHEN the tutor updates the following lessons
        # THEN the lesson is saved, because it does not go to the archived class
        async def test_changes_a_lesson_that_left_an_archived_workspace(
            self, use_case, uow, change_following, tutor_id, workspace, exception
        ):
            workspace.archive()
            exception.workspace_id = WorkspaceId(uuid4())
            change_following()

            await use_case(
                tutor_id, exception.id, UpdateLessonCommand(title="Test"), skip_conflicts=False
            )

            assert exception.title == "Test"
            uow.commit.assert_awaited_once()

        # GIVEN a changed lesson in an active class without other lessons of its series ahead
        # WHEN the tutor moves the following lessons to an archived class
        # THEN the request is refused, and nothing is written
        async def test_refuses_to_move_into_an_archived_workspace(
            self, use_case, writes, change_following, tutor_id, workspace, exception
        ):
            workspace.archive()
            exception.workspace_id = WorkspaceId(uuid4())
            change_following()

            with pytest.raises(InvalidStateError, match="Workspace is archived"):
                await use_case(
                    tutor_id,
                    exception.id,
                    UpdateLessonCommand(workspace_id=workspace.id),
                    skip_conflicts=False,
                )

            assert writes.mock_calls == []

        # GIVEN an opened lesson that was changed on its own, and later lessons of the rule
        # WHEN the tutor updates the following lessons
        # THEN the opened lesson takes the sent fields first, is queued with the series and returned
        async def test_changes_the_opened_lesson_too(
            self, use_case, writes, change_following, tutor_id, series, lessons, exception
        ):
            change_following(updated_lessons=lessons[2:])
            start = exception.scheduled_start

            answer = await use_case(
                tutor_id,
                exception.id,
                UpdateLessonCommand(description="No homework"),
                skip_conflicts=False,
            )

            assert writes.mock_calls == [
                call.update(exception),
                call.update_series(series),
                call.delete_many([]),
                call.find_conflicts(lessons[2:]),
                call.delete_many([]),
                call.update_many(lessons[2:]),
                call.queue(tutor_id, lesson_ids=[exception.id], series_ids=[series.id]),
                call.commit(),
            ]
            assert answer is exception
            assert (exception.title, exception.description) == ("Exam", "No homework")
            assert exception.scheduled_start == start
            assert exception.is_series_exception is True

        # GIVEN an opened lesson that was changed on its own, without later lessons of the rule
        # WHEN the tutor updates the following lessons
        # THEN the opened lesson is the only one that is written, and it is returned
        async def test_changes_the_opened_lesson_alone(
            self, use_case, uow, lesson_repo, change_following, tutor_id, exception
        ):
            change_following()

            answer = await use_case(
                tutor_id, exception.id, UpdateLessonCommand(title="Test"), skip_conflicts=False
            )

            assert answer is exception
            assert exception.title == "Test"
            lesson_repo.update.assert_awaited_once_with(exception)
            lesson_repo.move_to_series.assert_not_awaited()
            lesson_repo.update_many.assert_not_awaited()
            uow.commit.assert_awaited_once()

        # GIVEN an opened lesson that was changed on its own and starts right now
        # WHEN the tutor updates the following lessons
        # THEN the opened lesson is not changed or queued, and the earliest updated one is returned
        async def test_leaves_a_started_lesson_alone(
            self,
            use_case,
            lesson_repo,
            calendar_queue,
            change_following,
            freeze_now,
            tutor_id,
            series,
            lessons,
            exception,
        ):
            freeze_now(exception.scheduled_start)
            change_following(updated_lessons=lessons[2:])

            answer = await use_case(
                tutor_id, exception.id, UpdateLessonCommand(title="Test"), skip_conflicts=False
            )

            assert answer is lessons[2]
            assert exception.title == "Exam"
            lesson_repo.update.assert_not_awaited()
            calendar_queue.enqueue.assert_awaited_once_with(
                tutor_id, lesson_ids=[], series_ids=[series.id]
            )

        # GIVEN an opened lesson that was changed on its own and gets into another lesson
        # WHEN the tutor updates the following lessons and lets them skip dates
        # THEN the overlap of the opened lesson is reported, with no message and no commit
        async def test_reports_the_overlap_of_the_opened_lesson(
            self,
            use_case,
            uow,
            lesson_repo,
            calendar_queue,
            change_following,
            tutor_id,
            lessons,
            exception,
        ):
            error = ResourceConflictError("Lesson overlaps an existing lesson", uuid4())
            lesson_repo.update.side_effect = error
            change_following(updated_lessons=lessons[2:])

            with pytest.raises(ResourceConflictError) as raised:
                await use_case(
                    tutor_id,
                    exception.id,
                    UpdateLessonCommand(duration_minutes=90),
                    skip_conflicts=True,
                )

            assert raised.value is error
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

    class TestConflicts:
        # GIVEN two following lessons on dates that are taken by other lessons
        # WHEN the tutor updates the following lessons without the permission to skip dates
        # THEN both conflicts are reported, no lesson is written or queued, and there is no commit
        async def test_reports_every_taken_date(
            self, use_case, uow, lesson_repo, calendar_queue, change_following, tutor_id, lessons
        ):
            conflicts = [
                ScheduleConflict(lesson.scheduled_start, uuid4()) for lesson in lessons[1:3]
            ]
            lesson_repo.find_conflicts.return_value = conflicts
            change_following(updated_lessons=lessons[1:])

            with pytest.raises(ScheduleConflictError) as error:
                await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=False)

            assert error.value.conflicts == conflicts
            lesson_repo.update_many.assert_not_awaited()
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN an opened lesson and a later one on dates that are taken by other lessons
        # WHEN the tutor updates the following lessons and lets them skip dates
        # THEN both are deleted but not queued, and the earliest of the saved ones is returned
        async def test_leaves_out_the_taken_dates(
            self, use_case, writes, lesson_repo, change_following, tutor_id, series, lessons
        ):
            lesson_repo.find_conflicts.return_value = [
                ScheduleConflict(lessons[0].scheduled_start, uuid4()),
                ScheduleConflict(lessons[2].scheduled_start, uuid4()),
            ]
            change_following(updated_lessons=lessons)

            answer = await use_case(
                tutor_id, lessons[0].id, UpdateLessonCommand(), skip_conflicts=True
            )

            assert writes.mock_calls == [
                call.update_series(series),
                call.delete_many([]),
                call.find_conflicts(lessons),
                call.delete_many([lessons[0].id, lessons[2].id]),
                call.update_many([lessons[1], lessons[3]]),
                call.queue(tutor_id, lesson_ids=[], series_ids=[series.id]),
                call.commit(),
            ]
            assert answer is lessons[1]

        # GIVEN following lessons whose dates are all taken by other lessons
        # WHEN the tutor updates them and lets them skip dates
        # THEN all the conflicts are reported, nothing is updated or queued, and there is no commit
        async def test_reports_a_change_without_a_free_date(
            self, use_case, uow, lesson_repo, calendar_queue, change_following, tutor_id, lessons
        ):
            conflicts = [
                ScheduleConflict(lesson.scheduled_start, uuid4()) for lesson in lessons[1:]
            ]
            lesson_repo.find_conflicts.return_value = conflicts
            change_following(updated_lessons=lessons[1:])

            with pytest.raises(ScheduleConflictError) as error:
                await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=True)

            assert error.value.conflicts == conflicts
            lesson_repo.update_many.assert_not_awaited()
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a date that another request takes after the check
        # WHEN the following lessons are updated
        # THEN the conflict from the database reaches the caller, with no message and no commit
        async def test_reports_a_date_taken_after_the_check(
            self, use_case, uow, lesson_repo, calendar_queue, change_following, tutor_id, lessons
        ):
            error = ScheduleConflictError([ScheduleConflict(STARTS[1], uuid4())])
            lesson_repo.update_many.side_effect = error
            change_following(updated_lessons=lessons[1:])

            with pytest.raises(ScheduleConflictError) as raised:
                await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=True)

            assert raised.value is error
            calendar_queue.enqueue.assert_not_awaited()
            uow.commit.assert_not_awaited()


@pytest.mark.usefixtures("locked")
class TestDeleteFollowingLessons:
    @pytest.fixture
    def cut_following(self, monkeypatch, lessons) -> Mock:
        method = Mock(return_value=(lessons[1:3], lessons[3:]))
        monkeypatch.setattr(LessonSeries, "cut_following", method)
        return method

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, series_repo, calendar_queue
    ) -> DeleteFollowingLessonsUseCase:
        return DeleteFollowingLessonsUseCase(uow, lesson_repo, series_repo, calendar_queue)

    # GIVEN a series with a changed lesson before the opened one, and a changed and a charged after
    # WHEN the tutor deletes the opened lesson with the following ones
    # THEN the charged one leaves the series, the rest is deleted, and the last two are queued
    async def test_deletes_the_lessons_the_domain_names(
        self, use_case, writes, series_repo, cut_following, tutor_id, series, lessons
    ):
        lessons[0].is_series_exception = True
        lessons[2].is_series_exception = True

        await use_case(tutor_id, lessons[1].id)

        series_repo.get_for_update.assert_awaited_once_with(tutor_id, series.id)
        assert cut_following.call_args.args[:2] == (lessons[1], lessons)
        assert writes.mock_calls == [
            call.delete_many([lessons[1].id, lessons[2].id]),
            call.detach_from_series([lessons[3].id]),
            call.update_series(series),
            call.delete_if_empty(series.id),
            call.queue(tutor_id, lesson_ids=[lessons[2].id, lessons[3].id], series_ids=[series.id]),
            call.commit(),
        ]

    # GIVEN a series without following lessons
    # WHEN the tutor deletes the following lessons
    # THEN the error of the domain reaches the caller, and nothing is written
    async def test_writes_nothing_when_the_domain_refuses(
        self, use_case, writes, cut_following, tutor_id, lessons
    ):
        cut_following.side_effect = InvalidInputError("Refused")

        with pytest.raises(InvalidInputError, match="Refused"):
            await use_case(tutor_id, lessons[1].id)

        assert writes.mock_calls == []


@pytest.mark.usefixtures("locked")
class TestLockSeries:
    @pytest.fixture(params=["update", "delete"])
    def run(
        self,
        request,
        uow,
        lesson_repo,
        series_repo,
        calendar_queue,
        get_workspace,
        tutor_id,
        lessons,
    ):
        async def update() -> None:
            use_case = UpdateFollowingLessonsUseCase(
                uow, lesson_repo, series_repo, calendar_queue, get_workspace
            )
            await use_case(tutor_id, lessons[1].id, UpdateLessonCommand(), skip_conflicts=True)

        async def delete() -> None:
            use_case = DeleteFollowingLessonsUseCase(uow, lesson_repo, series_repo, calendar_queue)
            await use_case(tutor_id, lessons[1].id)

        return {"update": update, "delete": delete}[request.param]

    # GIVEN a lesson that was created on its own
    # WHEN the tutor updates or deletes it with the following lessons
    # THEN the request is refused, and nothing is locked or written
    async def test_refuses_a_lesson_without_a_series(
        self, run, writes, lesson_repo, series_repo, lesson
    ):
        lesson_repo.get_for_tutor.return_value = lesson

        with pytest.raises(InvalidInputError):
            await run()

        series_repo.get_for_update.assert_not_awaited()
        assert writes.mock_calls == []

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor updates or deletes it with the following lessons
    # THEN the lesson is reported as not found, and nothing is locked or written
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, run, writes, lesson_repo, series_repo, tutor_id, lessons
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lessons[1].id)

        with pytest.raises(ResourceNotFoundError):
            await run()

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lessons[1].id)
        series_repo.get_for_update.assert_not_awaited()
        assert writes.mock_calls == []

    # GIVEN a lesson that another request deleted while this one waited for the series
    # WHEN the tutor updates or deletes it with the following lessons
    # THEN the lesson is reported as not found, and nothing is written
    async def test_stops_when_the_lesson_is_gone_after_the_lock(
        self, run, writes, lesson_repo, series_repo, series, lessons
    ):
        lesson_repo.list_for_update.return_value = [lessons[0], *lessons[2:]]

        with pytest.raises(ResourceNotFoundError, match=f"Lesson not found: {lessons[1].id}"):
            await run()

        lesson_repo.list_for_update.assert_awaited_once_with(series.id)
        assert writes.mock_calls == []
