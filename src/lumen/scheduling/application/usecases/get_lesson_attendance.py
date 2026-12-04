from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import LessonParticipant
from lumen.scheduling.domain.interfaces.repositories import (
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import LessonId, UserId
from lumen.workspace.application.usecases import GetWorkspaceMembersUseCase


class GetLessonAttendanceUseCase:
    def __init__(
        self,
        lesson_repo: LessonRepository,
        attendance_repo: LessonAttendanceRepository,
        get_members: GetWorkspaceMembersUseCase,
    ) -> None:
        self.lesson_repo = lesson_repo
        self.attendance_repo = attendance_repo
        self.get_members = get_members

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> list[LessonParticipant]:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)
        if lesson.workspace_id is None:
            return []

        members = await self.get_members(tutor_id, lesson.workspace_id)
        absences = await self.attendance_repo.list_by_lesson(lesson.id)
        absence_by_student = {absence.tutor_student_id: absence for absence in absences}

        return [
            LessonParticipant(
                member=member,
                attendance=absence_by_student.get(member.membership.tutor_student_id),
            )
            for member in members
        ]
