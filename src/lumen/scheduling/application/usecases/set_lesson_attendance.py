from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.scheduling.application.dto import LessonParticipant, SetLessonAttendanceCommand
from lumen.scheduling.domain.entities import Lesson, LessonAttendance
from lumen.scheduling.domain.interfaces.repositories import (
    LessonAttendanceRepository,
    LessonRepository,
)
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId
from lumen.workspace.application.dto import WorkspaceMember
from lumen.workspace.application.usecases import GetWorkspaceMembersUseCase


class SetLessonAttendanceUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        lesson_repo: LessonRepository,
        attendance_repo: LessonAttendanceRepository,
        get_members: GetWorkspaceMembersUseCase,
    ) -> None:
        self.uow = uow
        self.lesson_repo = lesson_repo
        self.attendance_repo = attendance_repo
        self.get_members = get_members

    async def __call__(
        self,
        tutor_id: UserId,
        lesson_id: LessonId,
        tutor_student_id: TutorStudentId,
        command: SetLessonAttendanceCommand,
    ) -> LessonParticipant:
        lesson = await self.lesson_repo.get_by_id(lesson_id)
        if lesson is None or lesson.tutor_id != tutor_id:
            raise ResourceNotFoundError("Lesson", lesson_id)

        member = await self._find_participant(tutor_id, lesson, tutor_student_id)
        attendance = LessonAttendance(
            lesson_id=lesson.id,
            tutor_student_id=tutor_student_id,
            status=command.status,
            chargeable=command.chargeable,
            notified=command.notified,
        )
        await self.attendance_repo.save(attendance)
        await self.uow.commit()

        return LessonParticipant(member=member, attendance=attendance)

    async def _find_participant(
        self, tutor_id: UserId, lesson: Lesson, tutor_student_id: TutorStudentId
    ) -> WorkspaceMember:
        if lesson.workspace_id is not None:
            for member in await self.get_members(tutor_id, lesson.workspace_id):
                if member.membership.tutor_student_id == tutor_student_id:
                    return member

        raise ResourceNotFoundError("Lesson participant", tutor_student_id)
