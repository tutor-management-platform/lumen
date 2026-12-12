import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import ChangeLessonStatusCommand
from lumen.scheduling.application.usecases import ChangeLessonStatusUseCase
from lumen.scheduling.domain.entities import LessonStatus


@pytest.fixture
def use_case(uow, lesson_repo, calendar_queue) -> ChangeLessonStatusUseCase:
    return ChangeLessonStatusUseCase(uow, lesson_repo, calendar_queue)


class TestChangeLessonStatus:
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
