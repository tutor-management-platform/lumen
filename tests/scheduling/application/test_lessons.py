from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.identity.domain.entities import TutorProfile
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
from lumen.scheduling.domain.lesson import Lesson, LessonStatus, MeetingPlatform
from lumen.shared.domain.ids import LessonId, WorkspaceId
from lumen.shared.domain.value_objects import Money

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

    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, command
    ):
        created = await use_case(tutor_id, command)

        calendar_queue.enqueue.assert_awaited_once_with(tutor_id, created.id)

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
        workspace_repo,
        workspace,
        tutor_id,
        command,
        explicit,
        workspace_price,
        default_price,
        expected,
        asks_the_profile,
    ):
        workspace_repo.get_by_id.return_value = workspace.model_copy(
            update={"lesson_price": workspace_price}
        )
        get_profile.return_value = TutorProfile(
            user_id=tutor_id, default_lesson_price=default_price
        )

        created = await use_case(
            tutor_id, command.model_copy(update={"workspace_id": workspace.id, "price": explicit})
        )

        assert created.price == expected
        assert get_profile.await_count == asks_the_profile

    async def test_leaves_the_price_empty_without_a_profile(
        self, use_case, get_profile, tutor_id, command
    ):
        get_profile.return_value = None

        assert (await use_case(tutor_id, command)).price is None

    async def test_rejects_a_workspace_of_another_tutor(
        self, use_case, lesson_repo, other_tutor_id, workspace, command
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, command.model_copy(update={"workspace_id": workspace.id})
            )

        lesson_repo.create.assert_not_awaited()

    async def test_rejects_an_unknown_workspace(
        self, use_case, lesson_repo, workspace_repo, tutor_id, workspace, command
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, command.model_copy(update={"workspace_id": workspace.id}))

        lesson_repo.create.assert_not_awaited()

    def test_refuses_a_lesson_the_entity_would_refuse(self):
        with pytest.raises(ValueError, match="duration_minutes"):
            CreateLessonCommand(scheduled_start=SCHEDULED_START, duration_minutes=0)

    class TestMeetingLink:
        @pytest.mark.parametrize("blank", ["", "   "])
        async def test_treats_a_blank_link_as_missing(self, use_case, tutor_id, blank):
            created = await use_case(
                tutor_id,
                CreateLessonCommand(
                    scheduled_start=SCHEDULED_START, duration_minutes=60, meeting_url=blank
                ),
            )

            assert created.meeting_url is None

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
        lesson_repo.get_by_id.return_value = lesson
        return lesson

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

    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, lesson
    ):
        await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        calendar_queue.enqueue.assert_awaited_once_with(tutor_id, lesson.id)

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

    @pytest.mark.parametrize(
        "field", ["workspace_id", "title", "description", "meeting_url", "price"]
    )
    async def test_clears_an_optional_field_sent_as_none(
        self, use_case, tutor_id, filled_lesson, field
    ):
        updated = await use_case(tutor_id, filled_lesson.id, UpdateLessonCommand(**{field: None}))

        assert getattr(updated, field) is None

    async def test_keeps_the_schedule_sent_as_none(self, use_case, tutor_id, lesson):
        command = UpdateLessonCommand(scheduled_start=None, duration_minutes=None)

        updated = await use_case(tutor_id, lesson.id, command)

        assert updated.scheduled_start == datetime(2026, 9, 1, 17, 0, tzinfo=UTC)
        assert updated.duration_minutes == 60

    async def test_rejects_an_unknown_workspace(
        self, use_case, lesson_repo, workspace_repo, tutor_id, lesson, workspace
    ):
        workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, lesson.id, UpdateLessonCommand(workspace_id=workspace.id))

        lesson_repo.update.assert_not_awaited()

    async def test_rejects_a_workspace_of_another_tutor(
        self, use_case, lesson_repo, make_lesson, other_tutor_id, workspace
    ):
        lesson_repo.get_by_id.return_value = make_lesson(tutor_id=other_tutor_id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, LessonId(uuid4()), UpdateLessonCommand(workspace_id=workspace.id)
            )

        lesson_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_missing_or_foreign_lesson(
        self, use_case, lesson_repo, other_tutor_id, lesson, owner
    ):
        if owner == "missing":
            lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        lesson_repo.update.assert_not_awaited()

    class TestMeetingLink:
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

    async def test_cancels_the_lesson_with_the_charge_given(
        self, use_case, lesson_repo, uow, tutor_id, lesson
    ):
        command = ChangeLessonStatusCommand(status=LessonStatus.CANCELLED, chargeable=True)

        changed = await use_case(tutor_id, lesson.id, command)

        assert changed.status is LessonStatus.CANCELLED
        assert changed.chargeable is True
        lesson_repo.update.assert_awaited_once_with(lesson)
        uow.commit.assert_awaited_once()

    async def test_queues_the_lesson_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, lesson
    ):
        command = ChangeLessonStatusCommand(status=LessonStatus.CANCELLED, chargeable=False)

        await use_case(tutor_id, lesson.id, command)

        calendar_queue.enqueue.assert_awaited_once_with(tutor_id, lesson.id)

    async def test_completes_the_lesson(self, use_case, tutor_id, lesson):
        command = ChangeLessonStatusCommand(status=LessonStatus.COMPLETED)

        changed = await use_case(tutor_id, lesson.id, command)

        assert changed.status is LessonStatus.COMPLETED

    async def test_answers_not_found_for_an_unknown_lesson(
        self, use_case, lesson_repo, uow, tutor_id, lesson
    ):
        lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(
                tutor_id, lesson.id, ChangeLessonStatusCommand(status=LessonStatus.COMPLETED)
            )

        uow.commit.assert_not_awaited()

    async def test_hides_another_tutors_lesson(
        self, use_case, lesson_repo, uow, other_tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(
                other_tutor_id, lesson.id, ChangeLessonStatusCommand(status=LessonStatus.COMPLETED)
            )

        lesson_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestDeleteLesson:
    @pytest.fixture
    def use_case(self, uow, lesson_repo, calendar_queue) -> DeleteLessonUseCase:
        return DeleteLessonUseCase(uow, lesson_repo, calendar_queue)

    async def test_removes_the_lesson(self, use_case, lesson_repo, uow, tutor_id, lesson):
        await use_case(tutor_id, lesson.id)

        lesson_repo.delete.assert_awaited_once_with(lesson.id)
        uow.commit.assert_awaited_once()

    async def test_queues_the_removal_for_the_calendar(
        self, use_case, calendar_queue, tutor_id, lesson
    ):
        await use_case(tutor_id, lesson.id)

        calendar_queue.enqueue.assert_awaited_once_with(tutor_id, lesson.id)

    async def test_rejects_an_unknown_lesson(self, use_case, lesson_repo, tutor_id):
        lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, LessonId(uuid4()))

        lesson_repo.delete.assert_not_awaited()

    async def test_rejects_another_tutors_lesson(
        self, use_case, lesson_repo, other_tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id)

        lesson_repo.delete.assert_not_awaited()


class TestGetLesson:
    @pytest.fixture
    def use_case(self, lesson_repo) -> GetLessonUseCase:
        return GetLessonUseCase(lesson_repo)

    async def test_answers_the_lesson(self, use_case, lesson_repo, tutor_id, lesson):
        found = await use_case(tutor_id, lesson.id)

        assert found == lesson
        lesson_repo.get_by_id.assert_awaited_once_with(lesson.id)

    async def test_rejects_an_unknown_lesson(self, use_case, lesson_repo, tutor_id):
        lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, LessonId(uuid4()))

    async def test_rejects_another_tutors_lesson(self, use_case, other_tutor_id, lesson):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id)


class TestGetLessons:
    @pytest.fixture
    def use_case(self, lesson_repo) -> GetLessonsUseCase:
        lesson_repo.list_in_range.return_value = []
        return GetLessonsUseCase(lesson_repo)

    async def test_passes_the_filters_through(self, use_case, lesson_repo, tutor_id):
        workspace_id = WorkspaceId(uuid4())

        await use_case(tutor_id, START, END, LessonStatus.SCHEDULED, workspace_id)

        lesson_repo.list_in_range.assert_awaited_once_with(
            tutor_id, START, END, LessonStatus.SCHEDULED, workspace_id
        )

    async def test_accepts_the_widest_allowed_range(self, use_case, lesson_repo, tutor_id):
        await use_case(tutor_id, START, START + MAX_RANGE)

        lesson_repo.list_in_range.assert_awaited_once()

    @pytest.mark.parametrize("end", [START - timedelta(days=1), START], ids=["reversed", "empty"])
    async def test_rejects_a_range_that_does_not_move_forward(
        self, use_case, lesson_repo, tutor_id, end
    ):
        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, START, end)

        lesson_repo.list_in_range.assert_not_awaited()

    async def test_rejects_a_range_beyond_the_cap(self, use_case, lesson_repo, tutor_id):
        with pytest.raises(InvalidInputError):
            await use_case(tutor_id, START, START + MAX_RANGE + timedelta(seconds=1))

        lesson_repo.list_in_range.assert_not_awaited()
