from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from lumen.identity.domain.user import TutorProfile
from lumen.scheduling.application.lessons import (
    MAX_RANGE,
    ChangeLessonStatusCommand,
    ChangeLessonStatusUseCase,
    CreateLessonCommand,
    CreateLessonUseCase,
    DeleteLessonUseCase,
    GetLessonsUseCase,
    GetLessonUseCase,
    UpdateLessonCommand,
    UpdateLessonUseCase,
)
from lumen.scheduling.domain.lesson import Lesson, LessonStatus
from lumen.shared.domain.ids import LessonSeriesId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError, InvalidStateError, ResourceNotFoundError
from lumen.workspace.domain.workspace import Workspace

SCHEDULED_START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)
MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
FUTURE_START = datetime(2099, 9, 1, 17, 0, tzinfo=UTC)
START = datetime(2026, 9, 1, tzinfo=UTC)
END = START + timedelta(days=7)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")
WORKSPACE_PRICE = Money(amount=Decimal("90.00"), currency="PLN")
DEFAULT_PRICE = Money(amount=Decimal("120.00"), currency="PLN")
MEET = "https://meet.google.com/abc-mnop-xyz"
ZOOM = "https://us05web.zoom.us/j/85746065432?pwd=abc"


class TestCreateLesson:
    @pytest.fixture
    def get_profile(self, tutor_id) -> AsyncMock:
        return AsyncMock(return_value=TutorProfile(user_id=tutor_id))

    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, calendar_queue, get_workspace, get_profile
    ) -> CreateLessonUseCase:
        return CreateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace, get_profile)

    @pytest.fixture
    def command(self) -> CreateLessonCommand:
        return CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=60)

    # GIVEN a start and a duration without any other fields
    # WHEN the tutor creates a lesson
    # THEN it is stored as scheduled, and the other fields are empty
    async def test_stores_a_plain_scheduled_lesson(
        self, use_case, lesson_repo, uow, tutor_id, command
    ):
        created = await use_case(tutor_id, command)

        assert created.tutor_id == tutor_id
        assert created.scheduled_start == SCHEDULED_START
        assert created.duration_minutes == 60
        assert created.status is LessonStatus.SCHEDULED
        assert created.workspace_id is None
        assert created.price is None
        assert created.meeting_url is None
        lesson_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()

    # GIVEN a tutor
    # WHEN the tutor creates a lesson
    # THEN the lesson is queued for the calendar before the commit
    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, uow, tutor_id, command
    ):
        order = Mock()
        order.attach_mock(calendar_queue.enqueue_lesson, "queue_lesson")
        order.attach_mock(uow.commit, "commit")

        created = await use_case(tutor_id, command)

        assert order.mock_calls == [call.queue_lesson(created), call.commit()]

    # GIVEN a class of the tutor
    # WHEN the tutor creates a lesson with the class, a title, a description and a link
    # THEN the lesson has all of them
    async def test_keeps_the_optional_fields(self, use_case, tutor_id, workspace, command):
        created = await use_case(
            tutor_id,
            command.model_copy(
                update={
                    "workspace_id": workspace.id,
                    "title": "Past simple",
                    "description": "Bring the workbook",
                    "meeting_url": "https://meet.lumen.io/abc",
                }
            ),
        )

        assert created.workspace_id == workspace.id
        assert created.title == "Past simple"
        assert created.description == "Bring the workbook"
        assert created.meeting_url == "https://meet.lumen.io/abc"

    # GIVEN a price in the request, in the class and in the profile, with some of them missing
    # WHEN the tutor creates a lesson
    # THEN the request wins over the class, the class wins over the profile, or there is no price
    @pytest.mark.parametrize(
        ("explicit", "workspace_price", "default_price", "expected", "asks_the_profile"),
        [
            (PRICE, None, DEFAULT_PRICE, PRICE, False),
            (PRICE, WORKSPACE_PRICE, DEFAULT_PRICE, PRICE, False),
            (None, WORKSPACE_PRICE, DEFAULT_PRICE, WORKSPACE_PRICE, False),
            (None, None, DEFAULT_PRICE, DEFAULT_PRICE, True),
            (None, None, None, None, True),
        ],
        ids=["explicit", "explicit-over-workspace", "workspace", "profile", "none"],
    )
    async def test_picks_the_lesson_price(
        self,
        use_case,
        get_profile,
        get_workspace,
        workspace,
        tutor_id,
        command,
        explicit,
        workspace_price,
        default_price,
        expected,
        asks_the_profile,
    ):
        get_workspace.return_value = workspace.model_copy(update={"lesson_price": workspace_price})
        get_profile.return_value = TutorProfile(
            user_id=tutor_id, default_lesson_price=default_price
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id, "price": explicit})
        )

        assert created.price == expected
        assert get_profile.await_count == asks_the_profile

    # GIVEN a tutor without a profile
    # WHEN the tutor creates a lesson without a price
    # THEN the lesson has no price
    async def test_leaves_the_price_empty_without_a_profile(
        self, use_case, get_profile, tutor_id, command
    ):
        get_profile.return_value = None

        assert (await use_case(tutor_id, command)).price is None

    # GIVEN a class that the tutor does not have
    # WHEN the tutor creates a lesson in it
    # THEN the class is reported as not found, and nothing is stored
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, lesson_repo, get_workspace, uow, tutor_id, workspace, command
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, command.model_copy(update={"workspace_id": workspace.id}))

        get_workspace.assert_awaited_once_with(tutor_id, workspace.id)
        lesson_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN an archived class
    # WHEN the tutor creates a past or a future lesson in it
    # THEN the request is refused, and nothing is stored
    @pytest.mark.parametrize("start", [SCHEDULED_START, FUTURE_START], ids=["past", "future"])
    async def test_rejects_an_archived_workspace(
        self, use_case, lesson_repo, calendar_queue, uow, tutor_id, workspace, command, start
    ):
        workspace.archive()

        with pytest.raises(InvalidStateError, match="Workspace is archived"):
            await use_case(
                tutor_id,
                command.model_copy(update={"workspace_id": workspace.id, "scheduled_start": start}),
            )

        lesson_repo.create.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a duration of zero
    # WHEN a command to create a lesson is built
    # THEN the duration is refused
    def test_refuses_a_lesson_the_entity_would_refuse(self):
        with pytest.raises(ValueError, match="duration_minutes"):
            CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=0)

    class TestMeetingLink:
        # GIVEN a link that is empty or blank
        # WHEN the tutor creates a lesson with it
        # THEN the lesson has no link
        @pytest.mark.parametrize("blank", ["", "   "])
        async def test_treats_a_blank_link_as_missing(self, use_case, tutor_id, blank):
            created = await use_case(
                tutor_id,
                CreateLessonCommand(
                    scheduled_start=SCHEDULED_START, duration_minutes=60, meeting_url=blank
                ),
            )

            assert created.meeting_url is None

        # GIVEN a link of Google Meet or Zoom
        # WHEN the tutor creates a lesson with it
        # THEN the lesson keeps the link
        @pytest.mark.parametrize("meeting_url", [MEET, ZOOM], ids=["google-meet", "zoom"])
        async def test_stores_the_link(self, use_case, lesson_repo, tutor_id, command, meeting_url):
            created = await use_case(
                tutor_id, command.model_copy(update={"meeting_url": meeting_url})
            )

            assert created.meeting_url == meeting_url
            lesson_repo.create.assert_awaited_once_with(created)


class TestUpdateLesson:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, calendar_queue, get_workspace) -> UpdateLessonUseCase:
        return UpdateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace)

    @pytest.fixture
    def filled_lesson(self, make_lesson, lesson_repo, workspace) -> Lesson:
        lesson = make_lesson(
            workspace_id=workspace.id,
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.lumen.io/abc",
            price=PRICE,
        )
        lesson_repo.get_for_tutor.return_value = lesson
        return lesson

    # GIVEN a lesson of the tutor
    # WHEN the tutor sends a new value for every field
    # THEN all of them are written and saved
    async def test_writes_every_field_given(
        self, use_case, lesson_repo, uow, tutor_id, lesson, workspace
    ):
        command = UpdateLessonCommand(
            workspace_id=workspace.id,
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.lumen.io/abc",
            scheduled_start=MOVED_START,
            duration_minutes=90,
            price=PRICE,
        )

        updated = await use_case(tutor_id, lesson.id, command)

        assert updated.workspace_id == workspace.id
        assert updated.title == "Past simple"
        assert updated.description == "Bring the workbook"
        assert updated.meeting_url == "https://meet.lumen.io/abc"
        assert updated.scheduled_start == MOVED_START
        assert updated.duration_minutes == 90
        assert updated.price == PRICE
        lesson_repo.update.assert_awaited_once_with(lesson)
        uow.commit.assert_awaited_once()

    # GIVEN a lesson of the tutor
    # WHEN the tutor changes its title
    # THEN the lesson is queued for the calendar before the commit
    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, uow, tutor_id, lesson
    ):
        order = Mock()
        order.attach_mock(calendar_queue.enqueue_lesson, "queue_lesson")
        order.attach_mock(uow.commit, "commit")

        await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        assert order.mock_calls == [call.queue_lesson(lesson), call.commit()]

    # GIVEN a lesson of a series, or one without a series
    # WHEN the tutor updates it
    # THEN only the lesson of a series is saved as an exception, and it stays in its series
    @pytest.mark.parametrize("series_id", [LessonSeriesId(uuid4()), None], ids=["series", "alone"])
    async def test_marks_a_lesson_of_a_series_as_an_exception(
        self, use_case, lesson_repo, tutor_id, make_lesson, series_id
    ):
        lesson = make_lesson(series_id=series_id)
        lesson_repo.get_for_tutor.return_value = lesson

        await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        saved = lesson_repo.update.await_args.args[0]
        assert saved.is_series_exception is (series_id is not None)
        assert saved.series_id == series_id

    # GIVEN a lesson with every field filled
    # WHEN the tutor sends only a new title
    # THEN the title changes, and the other fields keep their values
    async def test_keeps_every_field_left_out(self, use_case, tutor_id, filled_lesson, workspace):
        updated = await use_case(
            tutor_id, filled_lesson.id, UpdateLessonCommand(title="Present perfect")
        )

        assert updated.title == "Present perfect"
        assert updated.workspace_id == workspace.id
        assert updated.description == "Bring the workbook"
        assert updated.meeting_url == "https://meet.lumen.io/abc"
        assert updated.price == PRICE
        assert updated.scheduled_start == datetime(2026, 9, 1, 17, 0, tzinfo=UTC)
        assert updated.duration_minutes == 60

    # GIVEN a lesson with every field filled
    # WHEN the tutor sends one of the optional fields as null
    # THEN this field is cleared
    @pytest.mark.parametrize(
        "field", ["workspace_id", "title", "description", "meeting_url", "price"]
    )
    async def test_clears_an_optional_field_sent_as_none(
        self, use_case, tutor_id, filled_lesson, field
    ):
        updated = await use_case(tutor_id, filled_lesson.id, UpdateLessonCommand(**{field: None}))

        assert getattr(updated, field) is None

    # GIVEN a class that the tutor does not have
    # WHEN the tutor moves a lesson to it
    # THEN the class is reported as not found, and nothing is stored
    async def test_rejects_a_workspace_the_tutor_does_not_have(
        self, use_case, lesson_repo, get_workspace, uow, tutor_id, lesson, workspace
    ):
        get_workspace.side_effect = ResourceNotFoundError("Workspace", workspace.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, UpdateLessonCommand(workspace_id=workspace.id))

        get_workspace.assert_awaited_once_with(tutor_id, workspace.id)
        lesson_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor updates it
    # THEN the lesson is reported as not found, and nothing is looked up, stored or queued
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, get_workspace, calendar_queue, uow, tutor_id, lesson, workspace
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, UpdateLessonCommand(workspace_id=workspace.id))

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id, for_update=True)
        get_workspace.assert_not_awaited()
        lesson_repo.update.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()

    class TestArchivedWorkspace:
        # GIVEN a past or a future lesson without a class, and an archived class
        # WHEN the tutor moves the lesson to the class
        # THEN the request is refused, and nothing is stored
        @pytest.mark.parametrize("start", [SCHEDULED_START, FUTURE_START], ids=["past", "future"])
        async def test_takes_no_lesson_in(
            self, use_case, lesson_repo, uow, tutor_id, make_lesson, workspace, start
        ):
            workspace.archive()
            lesson = make_lesson(scheduled_start=start)
            lesson_repo.get_for_tutor.return_value = lesson

            with pytest.raises(InvalidStateError, match="Workspace is archived"):
                await use_case(tutor_id, lesson.id, UpdateLessonCommand(workspace_id=workspace.id))

            lesson_repo.update.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a past lesson of an archived class
        # WHEN the tutor moves it to a future date
        # THEN the request is refused, and nothing is stored
        async def test_refuses_a_future_date(
            self, use_case, lesson_repo, calendar_queue, uow, tutor_id, filled_lesson, workspace
        ):
            workspace.archive()

            with pytest.raises(InvalidStateError, match="Workspace is archived"):
                await use_case(
                    tutor_id, filled_lesson.id, UpdateLessonCommand(scheduled_start=FUTURE_START)
                )

            lesson_repo.update.assert_not_awaited()
            calendar_queue.enqueue_lesson.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a past lesson of an archived class
        # WHEN the tutor corrects its title, its price or its date in the past
        # THEN the correction is saved
        @pytest.mark.parametrize(
            "command",
            [
                UpdateLessonCommand(title="Present perfect"),
                UpdateLessonCommand(price=DEFAULT_PRICE),
                UpdateLessonCommand(scheduled_start=MOVED_START),
            ],
            ids=["title", "price", "date"],
        )
        async def test_lets_the_past_be_corrected(
            self, use_case, lesson_repo, uow, tutor_id, filled_lesson, workspace, command
        ):
            workspace.archive()

            await use_case(tutor_id, filled_lesson.id, command)

            lesson_repo.update.assert_awaited_once_with(filled_lesson)
            uow.commit.assert_awaited_once()

        # GIVEN a past lesson of an archived class, and an active class
        # WHEN the tutor moves the lesson to the active class and to a future date
        # THEN the move is saved
        async def test_lets_a_lesson_out(
            self, use_case, get_workspace, tutor_id, filled_lesson, workspace
        ):
            workspace.archive()
            active = Workspace(tutor_id=tutor_id, name="Physics")
            get_workspace.side_effect = lambda _, workspace_id: {
                workspace.id: workspace,
                active.id: active,
            }[workspace_id]

            moved = await use_case(
                tutor_id,
                filled_lesson.id,
                UpdateLessonCommand(workspace_id=active.id, scheduled_start=FUTURE_START),
            )

            assert (moved.workspace_id, moved.scheduled_start) == (active.id, FUTURE_START)


class TestChangeLessonStatus:
    @pytest.fixture
    def use_case(
        self, uow, lesson_repo, calendar_queue, get_workspace
    ) -> ChangeLessonStatusUseCase:
        return ChangeLessonStatusUseCase(uow, lesson_repo, calendar_queue, get_workspace)

    # GIVEN a scheduled lesson
    # WHEN the tutor cancels it with a charge
    # THEN the lesson is cancelled, stays chargeable and is saved
    async def test_cancels_the_lesson_with_the_charge_given(
        self, use_case, lesson_repo, uow, tutor_id, lesson
    ):
        command = ChangeLessonStatusCommand(status=LessonStatus.CANCELLED, chargeable=True)

        changed = await use_case(tutor_id, lesson.id, command)

        assert changed.status is LessonStatus.CANCELLED
        assert changed.chargeable is True
        lesson_repo.update.assert_awaited_once_with(lesson)
        uow.commit.assert_awaited_once()

    # GIVEN a scheduled lesson
    # WHEN the tutor cancels it
    # THEN the lesson is queued for the calendar before the commit
    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, uow, tutor_id, lesson
    ):
        command = ChangeLessonStatusCommand(status=LessonStatus.CANCELLED, chargeable=False)
        order = Mock()
        order.attach_mock(calendar_queue.enqueue_lesson, "queue_lesson")
        order.attach_mock(uow.commit, "commit")

        await use_case(tutor_id, lesson.id, command)

        assert order.mock_calls == [call.queue_lesson(lesson), call.commit()]

    # GIVEN a scheduled lesson
    # WHEN the tutor marks it as completed
    # THEN the lesson is completed
    async def test_completes_the_lesson(self, use_case, tutor_id, lesson):
        command = ChangeLessonStatusCommand(status=LessonStatus.COMPLETED)

        changed = await use_case(tutor_id, lesson.id, command)

        assert changed.status is LessonStatus.COMPLETED

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor changes its status
    # THEN the lesson is reported as not found, and nothing is stored or queued
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, calendar_queue, uow, tutor_id, lesson
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id, lesson.id, ChangeLessonStatusCommand(status=LessonStatus.COMPLETED)
            )

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id, for_update=True)
        lesson_repo.update.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()

    class TestArchivedWorkspace:
        @pytest.fixture
        def cancelled_lesson(self, make_lesson, lesson_repo, workspace) -> Lesson:
            workspace.archive()
            lesson = make_lesson(
                workspace_id=workspace.id,
                scheduled_start=FUTURE_START,
                status=LessonStatus.CANCELLED,
                chargeable=True,
            )
            lesson_repo.get_for_tutor.return_value = lesson
            return lesson

        # GIVEN a cancelled lesson of an archived class that has not started
        # WHEN the tutor restores it
        # THEN the request is refused, and nothing is stored or queued
        async def test_refuses_to_restore_an_upcoming_lesson(
            self, use_case, lesson_repo, calendar_queue, uow, tutor_id, cancelled_lesson
        ):
            with pytest.raises(InvalidStateError, match="Workspace is archived"):
                await use_case(
                    tutor_id,
                    cancelled_lesson.id,
                    ChangeLessonStatusCommand(status=LessonStatus.SCHEDULED),
                )

            lesson_repo.update.assert_not_awaited()
            calendar_queue.enqueue_lesson.assert_not_awaited()
            uow.commit.assert_not_awaited()

        # GIVEN a cancelled lesson of an archived class that has already started
        # WHEN the tutor restores it
        # THEN the lesson is scheduled again and saved
        async def test_restores_a_past_lesson(self, use_case, uow, tutor_id, cancelled_lesson):
            cancelled_lesson.scheduled_start = SCHEDULED_START

            changed = await use_case(
                tutor_id,
                cancelled_lesson.id,
                ChangeLessonStatusCommand(status=LessonStatus.SCHEDULED),
            )

            assert changed.status is LessonStatus.SCHEDULED
            uow.commit.assert_awaited_once()

        # GIVEN a cancelled lesson of an archived class that has not started and is charged
        # WHEN the tutor drops the charge
        # THEN the lesson stays cancelled without a charge
        async def test_lets_the_charge_be_dropped(self, use_case, uow, tutor_id, cancelled_lesson):
            changed = await use_case(
                tutor_id,
                cancelled_lesson.id,
                ChangeLessonStatusCommand(status=LessonStatus.CANCELLED, chargeable=False),
            )

            assert (changed.status, changed.chargeable) == (LessonStatus.CANCELLED, False)
            uow.commit.assert_awaited_once()


class TestDeleteLesson:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, series_repo, calendar_queue) -> DeleteLessonUseCase:
        return DeleteLessonUseCase(uow, lesson_repo, series_repo, calendar_queue)

    # GIVEN a lesson of the tutor without a series
    # WHEN the tutor deletes it
    # THEN it is removed, the change is saved, and no series is touched
    async def test_removes_the_lesson(
        self, use_case, lesson_repo, series_repo, uow, tutor_id, lesson
    ):
        await use_case(tutor_id, lesson.id)

        lesson_repo.delete.assert_awaited_once_with(lesson.id)
        assert series_repo.mock_calls == []
        uow.commit.assert_awaited_once()

    # GIVEN a lesson of a series
    # WHEN the tutor deletes it
    # THEN the lesson goes between the lock and the check for an empty series, then it is queued
    async def test_locks_the_series_and_removes_it_when_it_is_empty(
        self, use_case, lesson_repo, series_repo, calendar_queue, uow, tutor_id, make_lesson
    ):
        lesson = make_lesson(series_id=LessonSeriesId(uuid4()))
        lesson_repo.get_for_tutor.return_value = lesson
        order = Mock()
        order.attach_mock(series_repo.get_for_update, "lock_series")
        order.attach_mock(lesson_repo.delete, "delete_lesson")
        order.attach_mock(series_repo.delete_if_empty, "delete_series")
        order.attach_mock(calendar_queue.enqueue_lesson, "queue_lesson")
        order.attach_mock(uow.commit, "commit")

        await use_case(tutor_id, lesson.id)

        assert order.mock_calls == [
            call.lock_series(tutor_id, lesson.series_id),
            call.delete_lesson(lesson.id),
            call.delete_series(lesson.series_id),
            call.queue_lesson(lesson),
            call.commit(),
        ]

    # GIVEN a lesson of the tutor
    # WHEN the tutor deletes it
    # THEN the lesson is queued for the calendar, so that its event is removed
    async def test_queues_the_removal_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, lesson
    ):
        await use_case(tutor_id, lesson.id)

        calendar_queue.enqueue_lesson.assert_awaited_once_with(lesson)

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor deletes it
    # THEN the lesson is reported as not found, and nothing is removed or queued
    async def test_stops_when_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, calendar_queue, uow, tutor_id, lesson
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id)

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        lesson_repo.delete.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetLesson:
    @pytest.fixture
    def use_case(self, lesson_repo) -> GetLessonUseCase:
        return GetLessonUseCase(lesson_repo)

    # GIVEN a lesson of the tutor
    # WHEN the tutor opens it by id
    # THEN it is read from the repository for this tutor
    async def test_answers_the_lesson(self, use_case, lesson_repo, tutor_id, lesson):
        found = await use_case(tutor_id, lesson.id)

        assert found == lesson
        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)

    # GIVEN a lesson that the tutor does not have
    # WHEN the tutor opens it by id
    # THEN the lesson is reported as not found
    async def test_passes_on_that_the_tutor_has_no_such_lesson(
        self, use_case, lesson_repo, tutor_id, lesson
    ):
        lesson_repo.get_for_tutor.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id)


class TestGetLessons:
    @pytest.fixture
    def use_case(self, lesson_repo) -> GetLessonsUseCase:
        lesson_repo.list_in_range.return_value = []
        return GetLessonsUseCase(lesson_repo)

    # GIVEN a range, a status and a class
    # WHEN the tutor lists the lessons with them
    # THEN the repository gets all of them unchanged
    async def test_passes_the_filters_through(self, use_case, lesson_repo, tutor_id):
        workspace_id = WorkspaceId(uuid4())

        await use_case(tutor_id, START, END, LessonStatus.SCHEDULED, workspace_id)

        lesson_repo.list_in_range.assert_awaited_once_with(
            tutor_id, START, END, LessonStatus.SCHEDULED, workspace_id
        )

    # GIVEN a range of exactly the largest allowed length
    # WHEN the tutor lists the lessons in it
    # THEN the range is accepted
    async def test_accepts_the_widest_allowed_range(self, use_case, lesson_repo, tutor_id):
        await use_case(tutor_id, START, START + MAX_RANGE)

        lesson_repo.list_in_range.assert_awaited_once()

    # GIVEN a range that is empty or ends before it starts
    # WHEN the tutor lists the lessons in it
    # THEN the range is refused, and nothing is read
    @pytest.mark.parametrize("end", [START - timedelta(days=1), START], ids=["reversed", "empty"])
    async def test_rejects_a_range_that_does_not_move_forward(
        self, use_case, lesson_repo, tutor_id, end
    ):
        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, START, end)

        lesson_repo.list_in_range.assert_not_awaited()

    # GIVEN a range that is one second longer than allowed
    # WHEN the tutor lists the lessons in it
    # THEN the range is refused, and nothing is read
    async def test_rejects_a_range_beyond_the_cap(self, use_case, lesson_repo, tutor_id):
        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, START, START + MAX_RANGE + timedelta(seconds=1))

        lesson_repo.list_in_range.assert_not_awaited()
