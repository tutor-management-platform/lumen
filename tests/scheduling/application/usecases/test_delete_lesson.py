from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.usecases import DeleteLessonUseCase
from lumen.shared.domain.ids import LessonId


@pytest.fixture
def use_case(uow, lesson_repo, calendar_queue) -> DeleteLessonUseCase:
    return DeleteLessonUseCase(uow, lesson_repo, calendar_queue)


class TestDeleteLesson:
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
