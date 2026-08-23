from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.usecases import GetLessonUseCase
from lumen.shared.domain.ids import LessonId


@pytest.fixture
def use_case(lesson_repo) -> GetLessonUseCase:
    return GetLessonUseCase(lesson_repo)


class TestGetLesson:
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
