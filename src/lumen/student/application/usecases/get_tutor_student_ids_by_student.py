from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.student.domain.enums import StudentStatus
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class GetTutorStudentIdsByStudentUseCase:
    def __init__(self, tutor_student_repo: TutorStudentRepository) -> None:
        self.tutor_student_repo = tutor_student_repo

    async def __call__(self, student_id: UserId) -> list[TutorStudentId]:
        return await self.tutor_student_repo.list_ids_by_student(student_id, StudentStatus.ACTIVE)
