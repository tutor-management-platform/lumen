from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.application.dto.student import UpdateStudentCommand
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class UpdateStudentUseCase(UseCase):
    def __init__(self, uow: UnitOfWork, tutor_student_repo: TutorStudentRepository) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo

    async def execute(
        self, tutor_id: TutorId, tutor_student_id: TutorStudentId, command: UpdateStudentCommand
    ) -> None:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)
        if entry.tutor_id != tutor_id:
            raise AccessDeniedError("Access denied")

        entry.update(notes=command.notes, custom_price=command.custom_price)
        await self.tutor_student_repo.update(entry)
        await self.uow.commit()
