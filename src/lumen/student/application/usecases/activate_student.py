from lumen.core.usecase import UseCase
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.application.usecases.ownership import load_owned_entry
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class ActivateStudentUseCase(UseCase):
    def __init__(self, tutor_student_repo: TutorStudentRepository) -> None:
        self.tutor_student_repo = tutor_student_repo

    async def execute(self, tutor_id: TutorId, tutor_student_id: TutorStudentId) -> None:
        entry = await load_owned_entry(self.tutor_student_repo, tutor_id, tutor_student_id)

        entry.activate()
        await self.tutor_student_repo.save(entry)
