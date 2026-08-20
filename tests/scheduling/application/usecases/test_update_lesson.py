from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import UpdateLessonCommand
from lumen.scheduling.application.usecases import UpdateLessonUseCase
from lumen.shared.domain.ids import LessonId
from lumen.shared.domain.value_objects import Money

MOVED_START = datetime(2026, 9, 2, 9, 0, tzinfo=UTC)
PRICE = Money(amount=Decimal("150.00"), currency="PLN")


@pytest.fixture
def use_case(uow, lesson_repo, get_workspace) -> UpdateLessonUseCase:
    return UpdateLessonUseCase(uow, lesson_repo, get_workspace)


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

    async def test_keeps_the_fields_left_out(self, use_case, tutor_id, lesson):
        updated = await use_case(tutor_id, lesson.id, UpdateLessonCommand(title="Past simple"))

        assert updated.title == "Past simple"
        assert updated.scheduled_start == lesson.scheduled_start
        assert updated.duration_minutes == 60
        assert updated.price is None

    async def test_bumps_the_update_timestamp(self, use_case, tutor_id, lesson):
        before = lesson.updated_at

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
