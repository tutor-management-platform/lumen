from datetime import UTC, date, datetime, time
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, sentinel
from uuid import uuid4

import pytest

from lumen.identity.domain.user import TutorProfile
from lumen.scheduling.application.series import (
    CreateLessonSeriesCommand,
    CreateLessonSeriesUseCase,
    GetLessonSeriesUseCase,
    ListLessonSeriesUseCase,
)
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.ports import LessonSeriesRepository
from lumen.scheduling.domain.series import LessonSeries, Weekday
from lumen.shared.domain.ids import LessonSeriesId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import (
    InvalidInputError,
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


@pytest.fixture
def series_repo() -> AsyncMock:
    repo = AsyncMock(spec=LessonSeriesRepository)
    repo.get_for_tutor.return_value = sentinel.summary
    return repo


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
        self, uow, lesson_repo, series_repo, get_user, get_workspace, get_profile
    ) -> CreateLessonSeriesUseCase:
        return CreateLessonSeriesUseCase(
            uow, lesson_repo, series_repo, get_user, get_workspace, get_profile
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
    def assert_nothing_saved(self, uow, lesson_repo, series_repo):
        def check() -> None:
            series_repo.create.assert_not_awaited()
            lesson_repo.create_many.assert_not_awaited()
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
        for item in [series, *lessons]:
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
        for item in [series, *lessons]:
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
        assert [item.price for item in [series, *lessons]] == [expected] * 4

    # GIVEN a series without conflicts
    # WHEN the tutor creates it
    # THEN the series is written before its lessons, the commit is last, and the summary is returned
    async def test_commits_after_the_series_its_lessons_and_the_summary(
        self, use_case, uow, lesson_repo, series_repo, tutor_id, command
    ):
        order = Mock()
        order.attach_mock(series_repo.create, "create_series")
        order.attach_mock(lesson_repo.create_many, "create_lessons")
        order.attach_mock(series_repo.get_for_tutor, "read_summary")
        order.attach_mock(uow.commit, "commit")

        summary = await use_case(tutor_id, command, skip_conflicts=False)

        assert [name for name, *_ in order.mock_calls] == [
            "create_series",
            "create_lessons",
            "read_summary",
            "commit",
        ]
        series, _ = saved(series_repo, lesson_repo)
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
        # THEN the conflict from the database reaches the caller, and there is no commit
        @pytest.mark.parametrize("skip_conflicts", [False, True])
        async def test_reports_a_date_taken_after_the_check(
            self, use_case, uow, lesson_repo, tutor_id, command, skip_conflicts
        ):
            error = ScheduleConflictError([ScheduleConflict(STARTS[1], uuid4())])
            lesson_repo.create_many.side_effect = error

            with pytest.raises(ScheduleConflictError) as raised:
                await use_case(tutor_id, command, skip_conflicts=skip_conflicts)

            assert raised.value is error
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
