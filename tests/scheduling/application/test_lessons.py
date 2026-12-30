from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from lumen.identity.application.users import UserSummary
from lumen.identity.domain.user import Role, TutorProfile
from lumen.scheduling.application.lessons import (
    MAX_RANGE,
    ChangeLessonStatusCommand,
    ChangeLessonStatusUseCase,
    CreateLessonCommand,
    CreateLessonUseCase,
    DeleteLessonUseCase,
    DescribeStudentLessonsUseCase,
    GetLessonsUseCase,
    GetLessonUseCase,
    GetStudentLessonsUseCase,
    GetStudentLessonUseCase,
    UpdateLessonCommand,
    UpdateLessonUseCase,
)
from lumen.scheduling.domain.absence import Attendance, LessonAbsence
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.shared.domain.ids import LessonSeriesId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidInputError, ResourceNotFoundError
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership

SCHEDULED_START = datetime(2026, 9, 1, 17, 0, tzinfo=UTC)
MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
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
        assert created.meeting_platform is None
        assert created.meeting_id is None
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

        # GIVEN a link generated in Google Meet or Zoom
        # WHEN the tutor creates a lesson with it
        # THEN the lesson keeps the link, the platform and the id of the meeting
        @pytest.mark.parametrize(
            ("meeting_url", "platform", "meeting_id"),
            [
                (MEET, MeetingPlatform.GOOGLE_MEET, "spaces/jQCFfuBOdN5z"),
                (ZOOM, MeetingPlatform.ZOOM, "85746065432"),
            ],
            ids=["google-meet", "zoom"],
        )
        async def test_stores_the_meeting_of_a_generated_link(
            self, use_case, lesson_repo, tutor_id, command, meeting_url, platform, meeting_id
        ):
            created = await use_case(
                tutor_id,
                command.model_copy(
                    update={
                        "meeting_url": meeting_url,
                        "meeting_platform": platform,
                        "meeting_id": meeting_id,
                    }
                ),
            )

            assert created.meeting_url == meeting_url
            assert created.meeting_platform is platform
            assert created.meeting_id == meeting_id
            lesson_repo.create.assert_awaited_once_with(created)

        # GIVEN a platform and a meeting id without a link
        # WHEN the tutor creates a lesson with them
        # THEN both are ignored
        async def test_ignores_a_meeting_without_a_link(self, use_case, tutor_id, command):
            created = await use_case(
                tutor_id,
                command.model_copy(
                    update={"meeting_platform": MeetingPlatform.ZOOM, "meeting_id": "85746065432"}
                ),
            )

            assert created.meeting_platform is None
            assert created.meeting_id is None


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

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        get_workspace.assert_not_awaited()
        lesson_repo.update.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()

    class TestMeetingLink:
        # GIVEN a lesson without a link
        # WHEN the tutor sends a link generated in Zoom
        # THEN the lesson keeps the platform and the id of the meeting
        async def test_remembers_the_meeting_of_a_generated_link(self, use_case, tutor_id, lesson):
            updated = await use_case(
                tutor_id,
                lesson.id,
                UpdateLessonCommand(
                    meeting_url="https://us05web.zoom.us/j/85746065432?pwd=abc",
                    meeting_platform=MeetingPlatform.ZOOM,
                    meeting_id="85746065432",
                ),
            )

            assert updated.meeting_platform is MeetingPlatform.ZOOM
            assert updated.meeting_id == "85746065432"


class TestChangeLessonStatus:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, calendar_queue) -> ChangeLessonStatusUseCase:
        return ChangeLessonStatusUseCase(uow, lesson_repo, calendar_queue)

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

        lesson_repo.get_for_tutor.assert_awaited_once_with(tutor_id, lesson.id)
        lesson_repo.update.assert_not_awaited()
        calendar_queue.enqueue_lesson.assert_not_awaited()
        uow.commit.assert_not_awaited()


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


JOINED = datetime(2026, 8, 1, tzinfo=UTC)
UPCOMING = datetime(2099, 9, 1, 17, 0, tzinfo=UTC)


def summary(user_id: UserId, full_name: str, role: Role = Role.TUTOR) -> UserSummary:
    return UserSummary(id=user_id, full_name=full_name, email="someone@lumen.io", role=role)


@pytest.fixture
def student_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_workspace(other_tutor_id) -> Workspace:
    return Workspace(tutor_id=other_tutor_id, name="Physics")


@pytest.fixture
def membership(workspace) -> WorkspaceMembership:
    return WorkspaceMembership(
        workspace_id=workspace.id, tutor_student_id=TutorStudentId(uuid4()), added_at=JOINED
    )


@pytest.fixture
def other_membership(other_workspace) -> WorkspaceMembership:
    return WorkspaceMembership(
        workspace_id=other_workspace.id,
        tutor_student_id=TutorStudentId(uuid4()),
        added_at=JOINED,
    )


@pytest.fixture
def get_membership_history(membership, other_membership) -> AsyncMock:
    return AsyncMock(return_value=[membership, other_membership])


@pytest.fixture
def get_users(tutor_id, other_tutor_id) -> AsyncMock:
    return AsyncMock(
        return_value=[summary(tutor_id, "Ada Lovelace"), summary(other_tutor_id, "Eve Curie")]
    )


@pytest.fixture
def get_accessible_workspace_ids(workspace, other_workspace) -> AsyncMock:
    return AsyncMock(return_value=[workspace.id, other_workspace.id])


@pytest.fixture
def describe(absence_repo, get_membership_history, get_users) -> DescribeStudentLessonsUseCase:
    absence_repo.list_for_students.return_value = []
    return DescribeStudentLessonsUseCase(absence_repo, get_membership_history, get_users)


@pytest.fixture
def priced(make_lesson, workspace):
    def build(**overrides) -> Lesson:
        return make_lesson(**({"workspace_id": workspace.id, "price": PRICE} | overrides))

    return build


def absence(lesson: Lesson, membership: WorkspaceMembership, chargeable: bool) -> LessonAbsence:
    return LessonAbsence(
        lesson_id=lesson.id,
        tutor_student_id=membership.tutor_student_id,
        chargeable=chargeable,
        notified=True,
    )


class TestGetStudentLessons:
    @pytest.fixture
    def use_case(
        self, lesson_repo, get_accessible_workspace_ids, describe
    ) -> GetStudentLessonsUseCase:
        lesson_repo.list_in_workspaces.return_value = []
        return GetStudentLessonsUseCase(lesson_repo, get_accessible_workspace_ids, describe)

    # GIVEN a student in a class of each of two tutors, with a lesson in each class
    # WHEN the student lists the lessons in a range with a status
    # THEN both lessons are read from both classes and come with their own tutor
    async def test_lists_the_lessons_of_every_tutor(
        self,
        use_case,
        lesson_repo,
        priced,
        workspace,
        other_workspace,
        other_tutor_id,
        student_id,
    ):
        math = priced(title="Math")
        physics = priced(title="Physics", workspace_id=other_workspace.id, tutor_id=other_tutor_id)
        lesson_repo.list_in_workspaces.return_value = [math, physics]

        lessons = await use_case(student_id, START, END, LessonStatus.COMPLETED)

        assert [(entry.lesson.title, entry.tutor.full_name) for entry in lessons] == [
            ("Math", "Ada Lovelace"),
            ("Physics", "Eve Curie"),
        ]
        lesson_repo.list_in_workspaces.assert_awaited_once_with(
            [workspace.id, other_workspace.id], START, END, LessonStatus.COMPLETED
        )

    # GIVEN a student in two classes
    # WHEN the student lists the lessons of one of them
    # THEN only that class is read
    async def test_narrows_the_lessons_to_one_workspace(
        self, use_case, lesson_repo, other_workspace, student_id
    ):
        await use_case(student_id, START, END, workspace_id=other_workspace.id)

        lesson_repo.list_in_workspaces.assert_awaited_once_with(
            [other_workspace.id], START, END, None
        )

    # GIVEN a class that the student cannot see
    # WHEN the student lists the lessons of it
    # THEN the list is empty, and no lesson is read
    async def test_answers_an_empty_list_for_a_foreign_workspace(
        self, use_case, lesson_repo, student_id
    ):
        assert await use_case(student_id, START, END, workspace_id=WorkspaceId(uuid4())) == []

        lesson_repo.list_in_workspaces.assert_not_awaited()

    # GIVEN a student without a class to see, being removed or having only archived ones
    # WHEN the student lists the lessons
    # THEN the list is empty, and no lesson is read
    async def test_answers_an_empty_list_without_an_accessible_workspace(
        self, use_case, lesson_repo, get_accessible_workspace_ids, student_id
    ):
        get_accessible_workspace_ids.return_value = []

        assert await use_case(student_id, START, END) == []

        get_accessible_workspace_ids.assert_awaited_once_with(student_id)
        lesson_repo.list_in_workspaces.assert_not_awaited()

    # GIVEN a range that ends before it starts or is longer than allowed
    # WHEN the student lists the lessons in it
    # THEN the range is refused, and nothing is read
    @pytest.mark.parametrize(
        "end",
        [START - timedelta(days=1), START + MAX_RANGE + timedelta(seconds=1)],
        ids=["reversed", "too-wide"],
    )
    async def test_keeps_the_range_rules(
        self, use_case, lesson_repo, get_accessible_workspace_ids, student_id, end
    ):
        with pytest.raises(InvalidInputError):
            await use_case(student_id, START, end)

        get_accessible_workspace_ids.assert_not_awaited()
        lesson_repo.list_in_workspaces.assert_not_awaited()


class TestGetStudentLesson:
    @pytest.fixture
    def use_case(
        self, lesson_repo, get_accessible_workspace_ids, describe
    ) -> GetStudentLessonUseCase:
        return GetStudentLessonUseCase(lesson_repo, get_accessible_workspace_ids, describe)

    # GIVEN a lesson in a class of the student
    # WHEN the student opens it
    # THEN it is read within the classes of the student and comes with its tutor
    async def test_returns_a_lesson_of_an_accessible_workspace(
        self, use_case, lesson_repo, priced, workspace, other_workspace, student_id
    ):
        lesson = priced()
        lesson_repo.get_in_workspaces.return_value = lesson

        entry = await use_case(student_id, lesson.id)

        assert (entry.lesson, entry.tutor.full_name) == (lesson, "Ada Lovelace")
        lesson_repo.get_in_workspaces.assert_awaited_once_with(
            [workspace.id, other_workspace.id], lesson.id
        )

    # GIVEN a lesson out of the classes of the student
    # WHEN the student opens it
    # THEN the lesson is not found
    async def test_hides_a_lesson_out_of_reach(self, use_case, lesson_repo, lesson, student_id):
        lesson_repo.get_in_workspaces.side_effect = ResourceNotFoundError("Lesson", lesson.id)

        with pytest.raises(ResourceNotFoundError, match="Lesson"):
            await use_case(student_id, lesson.id)


class TestDescribeStudentLessons:
    # GIVEN lessons in classes of two tutors
    # WHEN they are described for the student
    # THEN the tutors, memberships and own absences are each read once for all lessons
    async def test_reads_everything_in_bulk(
        self,
        describe,
        absence_repo,
        get_users,
        get_membership_history,
        priced,
        membership,
        other_membership,
        other_workspace,
        other_tutor_id,
        tutor_id,
        student_id,
    ):
        lessons = [
            priced(),
            priced(scheduled_start=SCHEDULED_START + timedelta(days=7)),
            priced(workspace_id=other_workspace.id, tutor_id=other_tutor_id),
        ]

        await describe(student_id, lessons)

        get_membership_history.assert_awaited_once_with(student_id)
        [tutor_ids] = get_users.await_args.args
        assert sorted(tutor_ids) == sorted([tutor_id, other_tutor_id])
        lesson_ids, tutor_student_ids = absence_repo.list_for_students.await_args.args
        assert lesson_ids == [lesson.id for lesson in lessons]
        assert sorted(tutor_student_ids) == sorted(
            [membership.tutor_student_id, other_membership.tutor_student_id]
        )
        get_users.assert_awaited_once()
        absence_repo.list_for_students.assert_awaited_once()

    # GIVEN no lessons
    # WHEN they are described for the student
    # THEN nothing is read
    async def test_reads_nothing_for_no_lessons(
        self, describe, absence_repo, get_users, student_id
    ):
        assert await describe(student_id, []) == []

        get_users.assert_not_awaited()
        absence_repo.list_for_students.assert_not_awaited()

    # GIVEN a completed lesson, a scheduled one and one before the student joined
    # WHEN they are described for the student
    # THEN only the completed lesson after joining is attended and charged
    async def test_marks_attendance_and_payment(self, describe, priced, student_id):
        completed = priced()
        scheduled = priced(scheduled_start=UPCOMING)
        before = priced(scheduled_start=JOINED - timedelta(days=1))

        described = await describe(student_id, [completed, scheduled, before])

        assert [(entry.attendance, entry.pays) for entry in described] == [
            (Attendance.ATTENDED, True),
            (None, None),
            (None, False),
        ]

    # GIVEN two completed lessons that the student missed, once excused from payment
    # WHEN they are described for the student
    # THEN both are absent, and only the one without the excuse is charged
    async def test_reports_the_own_absence(
        self, describe, absence_repo, priced, membership, student_id
    ):
        charged, excused = priced(), priced(scheduled_start=SCHEDULED_START + timedelta(days=7))
        absence_repo.list_for_students.return_value = [
            absence(charged, membership, chargeable=True),
            absence(excused, membership, chargeable=False),
        ]

        described = await describe(student_id, [charged, excused])

        assert [(entry.attendance, entry.pays) for entry in described] == [
            (Attendance.ABSENT, True),
            (Attendance.ABSENT, False),
        ]

    # GIVEN a completed lesson of a class without a price and one cancelled without payment
    # WHEN they are described for the student
    # THEN the student attended the first, and neither is charged
    async def test_does_not_charge_a_free_or_freely_cancelled_lesson(
        self, describe, priced, student_id
    ):
        free = priced(price=None)
        cancelled = priced(scheduled_start=SCHEDULED_START + timedelta(days=7))
        cancelled.change_status(LessonStatus.CANCELLED)

        described = await describe(student_id, [free, cancelled])

        assert [(entry.attendance, entry.pays) for entry in described] == [
            (Attendance.ATTENDED, False),
            (None, False),
        ]

    # GIVEN a lesson planned for later that the tutor cancelled with payment due
    # WHEN it is described for the student
    # THEN it is charged already
    async def test_charges_a_planned_lesson_cancelled_with_payment(
        self, describe, priced, student_id
    ):
        cancelled = priced(scheduled_start=UPCOMING)
        cancelled.change_status(LessonStatus.CANCELLED, chargeable=True)

        [entry] = await describe(student_id, [cancelled])

        assert (entry.attendance, entry.pays) == (None, True)
