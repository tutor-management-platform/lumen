from lumen.shared.domain.ids import StudentId, TutorId
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class StudentRosterQueryService:
    def __init__(self, tutor_student_repo: TutorStudentRepository) -> None:
        self.tutor_student_repo = tutor_student_repo

    async def exists_in_roster(self, tutor_id: TutorId, student_id: StudentId) -> bool:
        return await self.tutor_student_repo.exists(tutor_id, student_id)
