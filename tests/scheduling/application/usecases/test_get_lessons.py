from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidInputError
from lumen.scheduling.application.usecases import GetLessonsUseCase
from lumen.scheduling.application.usecases.get_lessons import MAX_RANGE
from lumen.scheduling.domain.entities import LessonStatus
from lumen.shared.domain.ids import WorkspaceId

START = datetime(2026, 9, 1, tzinfo=UTC)
END = START + timedelta(days=7)


@pytest.fixture
def use_case(lesson_repo) -> GetLessonsUseCase:
    lesson_repo.list_in_range.return_value = []
    return GetLessonsUseCase(lesson_repo)


class TestGetLessons:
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
