from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.application.dto.student import UpdateStudentCommand
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class UpdateStudentUseCase:
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def __call__(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId, command: UpdateStudentCommand
    ) -> None:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None or entry.tutor_id != tutor_id:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)

        entry.update(notes=command.notes, custom_lesson_price=command.custom_lesson_price)
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()
