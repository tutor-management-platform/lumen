from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.domain.interfaces.repositories import (
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId


class ResetLessonAttendanceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        attendance_repo: LessonAttendanceRepository,
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.attendance_repo = attendance_repo

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, tutor_student_id: TutorStudentId
    ) -> None:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        await self.attendance_repo.delete(lesson_id, tutor_student_id)
        await self.uow.commit()
