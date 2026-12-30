from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict

from lumen.core.db.uow import UnitOfWork
from lumen.scheduling.domain.absence import LessonAbsence
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.domain.ports import LessonAbsenceRepository, LessonRepository
from lumen.shared.domain.ids import LessonId, TutorStudentId, UserId
from lumen.shared.errors import ResourceNotFoundError
from lumen.workspace.application.members import GetWorkspaceMembersUseCase, WorkspaceMember


class SetLessonAttendanceCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    chargeable: bool
    notified: bool


class LessonParticipant(BaseModel):
    member: WorkspaceMember
    absence: LessonAbsence | None


@dataclass(frozen=True, slots=True)
class GetLessonAttendanceUseCase:
    lesson_repo: LessonRepository
    absence_repo: LessonAbsenceRepository
    get_members: GetWorkspaceMembersUseCase

    async def __call__(self, tutor_id: UserId, lesson_id: LessonId) -> list[LessonParticipant]:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)
        if lesson.details.workspace_id is None:
            return []

        members = await self.get_members(
            tutor_id, lesson.details.workspace_id, lesson.scheduled_start
        )
        absences = await self.absence_repo.list_by_lesson(lesson.id)
        absence_by_student = {absence.tutor_student_id: absence for absence in absences}

        return [
            LessonParticipant(
                member=member,
                absence=absence_by_student.get(member.membership.tutor_student_id),
            )
            for member in members
        ]


@dataclass(frozen=True, slots=True)
class SetLessonAttendanceUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    absence_repo: LessonAbsenceRepository
    get_members: GetWorkspaceMembersUseCase

    async def __call__(
        self,
        tutor_id: UserId,
        lesson_id: LessonId,
        tutor_student_id: TutorStudentId,
        command: SetLessonAttendanceCommand,
    ) -> LessonParticipant:
        lesson = await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)

        member = await self._find_participant(tutor_id, lesson, tutor_student_id)
        absence = LessonAbsence(
            lesson_id=lesson.id,
            tutor_student_id=tutor_student_id,
            chargeable=command.chargeable,
            notified=command.notified,
        )
        await self.absence_repo.save(absence)
        await self.uow.commit()

        return LessonParticipant(member=member, absence=absence)

    async def _find_participant(
        self, tutor_id: UserId, lesson: Lesson, tutor_student_id: TutorStudentId
    ) -> WorkspaceMember:
        if lesson.details.workspace_id is not None:
            for member in await self.get_members(
                tutor_id, lesson.details.workspace_id, lesson.scheduled_start
            ):
                if member.membership.tutor_student_id == tutor_student_id:
                    return member

        raise ResourceNotFoundError("Lesson participant", tutor_student_id)


@dataclass(frozen=True, slots=True)
class ResetLessonAttendanceUseCase:
    uow: UnitOfWork
    lesson_repo: LessonRepository
    absence_repo: LessonAbsenceRepository

    async def __call__(
        self, tutor_id: UserId, lesson_id: LessonId, tutor_student_id: TutorStudentId
    ) -> None:
        await self.lesson_repo.get_for_tutor(tutor_id, lesson_id)

        await self.absence_repo.delete(lesson_id, tutor_student_id)
        await self.uow.commit()
