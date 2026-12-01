from collections import defaultdict

from lumen.scheduling.application.dto import BillableLesson
from lumen.scheduling.domain.entities import LessonStatus
from lumen.scheduling.domain.interfaces.repositories import (
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow


class GetBillableLessonsUseCase:
    def __init__(
        self, lesson_repo: LessonRepository, attendance_repo: LessonAttendanceRepository
    ) -> None:
        self.lesson_repo = lesson_repo
        self.attendance_repo = attendance_repo

    async def __call__(self, tutor_id: UserId) -> list[BillableLesson]:
        now = utcnow()
        lessons = await self.lesson_repo.list_billable(tutor_id, now)
        excused: dict[LessonId, set[TutorStudentId]] = defaultdict(set)
        for absence in await self.attendance_repo.list_uncharged_by_tutor(tutor_id):
            excused[absence.lesson_id].add(absence.tutor_student_id)

        return [
            BillableLesson(
                lesson_id=lesson.id,
                workspace_id=lesson.workspace_id,
                scheduled_start=lesson.scheduled_start,
                price=lesson.price,
                excused=frozenset(excused[lesson.id])
                if lesson.status_at(now) is LessonStatus.COMPLETED
                else frozenset(),
            )
            for lesson in lessons
            if lesson.workspace_id is not None
            and lesson.price is not None
            and lesson.is_chargeable_at(now)
        ]
