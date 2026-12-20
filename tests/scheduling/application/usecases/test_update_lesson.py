from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import UpdateLessonCommand
from lumen.scheduling.application.usecases import UpdateLessonUseCase
from lumen.scheduling.domain.entities import Lesson, MeetingPlatform
from lumen.shared.domain.ids import LessonId
from lumen.shared.domain.value_objects import Money

PAST = datetime(2020, 1, 1, tzinfo=UTC)

MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def use_case(uow, lesson_repo, calendar_queue, get_workspace) -> UpdateLessonUseCase:
    return UpdateLessonUseCase(uow, lesson_repo, calendar_queue, get_workspace)


@pytest.fixture
def filled_lesson(make_lesson, lesson_repo, workspace) -> Lesson:
    lesson = make_lesson(
        workspace_id=workspace.id,
        title="Past simple",
        description="Bring the workbook",
        meeting_url="https://meet.lumen.io/abc",
        price=PRICE,
    )
    lesson_repo.get_by_id.return_value = lesson
    return lesson


class TestUpdateLesson:
    async def test_writes_every_field_given(self, use_case, lesson_repo, uow, tutor_id, lesson):
        command = UpdateLessonCommand(
            title="Past simple",
            description="Bring the workbook",
            meeting_url="https://meet.lumen.io/abc",
            scheduled_start=MOVED_START,
            duration_minutes=90,
            price=PRICE,
        )

        updated = await use_case(tutor_id, lesson.id, command)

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

    async def test_keeps_the_fields_left_out(self, use_case, tutor_id, lesson):
        updated = await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        assert updated.title == "Past simple"
        assert updated.scheduled_start == lesson.scheduled_start
        assert updated.duration_minutes == 60
        assert updated.price is None

    async def test_keeps_the_optional_fields_left_out(
        self, use_case, tutor_id, filled_lesson, workspace
    ):
        command = UpdateLessonCommand(duration_minutes=90)

        updated = await use_case(tutor_id, filled_lesson.id, command)

        assert updated.workspace_id == workspace.id
        assert updated.title == "Past simple"
        assert updated.description == "Bring the workbook"
        assert updated.meeting_url == "https://meet.lumen.io/abc"
        assert updated.price == PRICE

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

    async def test_bumps_the_update_timestamp(self, use_case, tutor_id, lesson):
        before = lesson.updated_at = PAST

        updated = await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        assert updated.updated_at > before

    async def test_attaches_the_lesson_to_the_workspace(
        self, use_case, tutor_id, lesson, workspace
    ):
        command = UpdateLessonCommand(workspace_id=workspace.id)

        updated = await use_case(tutor_id, lesson.id, command)

        assert updated.workspace_id == workspace.id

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

    async def test_rejects_an_unknown_lesson(self, use_case, lesson_repo, tutor_id):
        lesson_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, LessonId(uuid4()), UpdateLessonCommand(title="Past simple"))

        lesson_repo.update.assert_not_awaited()

    async def test_rejects_another_tutors_lesson(
        self, use_case, lesson_repo, other_tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        lesson_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("duration", [0, -30])
    def test_rejects_a_non_positive_duration(self, duration):
        with pytest.raises(ValueError, match="duration_minutes"):
            UpdateLessonCommand(duration_minutes=duration)

    @pytest.mark.parametrize("title", ["", "   ", "x" * 256])
    def test_rejects_an_unusable_title(self, title):
        with pytest.raises(ValueError, match="title"):
            UpdateLessonCommand(title=title)

    def test_rejects_a_naive_scheduled_start(self):
        with pytest.raises(ValueError, match="scheduled_start"):
            UpdateLessonCommand(scheduled_start=MOVED_START.replace(tzinfo=None))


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

    async def test_keeps_a_typed_link_without_a_meeting(self, use_case, tutor_id, lesson):
        updated = await use_case(
            tutor_id, lesson.id, UpdateLessonCommand(meeting_url="https://zoom.us/j/1")
        )

        assert updated.meeting_platform is None
        assert updated.meeting_id is None
