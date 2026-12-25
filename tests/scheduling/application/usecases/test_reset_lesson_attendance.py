from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.attendance import ResetLessonAttendanceUseCase
from lumen.shared.domain.ids import TutorStudentId


@pytest.fixture
def use_case(uow, lesson_repo, attendance_repo) -> ResetLessonAttendanceUseCase:
    return ResetLessonAttendanceUseCase(uow, lesson_repo, attendance_repo)


class TestResetLessonAttendance:
    async def test_drops_the_mark(self, use_case, attendance_repo, uow, tutor_id, lesson):
        tutor_student_id = TutorStudentId(uuid4())

        await use_case(tutor_id, lesson.id, tutor_student_id)

        attendance_repo.delete.assert_awaited_once_with(lesson.id, tutor_student_id)
        uow.commit.assert_awaited_once()

    async def test_hides_another_tutors_lesson(
        self, use_case, attendance_repo, uow, other_tutor_id, lesson
    ):
        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, lesson.id, TutorStudentId(uuid4()))

        attendance_repo.delete.assert_not_awaited()
        uow.commit.assert_not_awaited()
