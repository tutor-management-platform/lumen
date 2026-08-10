from lumen.core.errors import AccessDeniedError, ResourceNotFoundError
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.application.dto.student import StudentEntry
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class GetStudentDetailUseCase:
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, tutor_id: TutorId, tutor_student_id: TutorStudentId) -> StudentEntry:
        entry = await self.tutor_student_repo.get_by_id(tutor_student_id)
        if entry is None:
            raise ResourceNotFoundError("TutorStudent", tutor_student_id)
        if entry.tutor_id != tutor_id:
            raise AccessDeniedError("Access denied")

        student = await self.user_repo.get_by_id(entry.student_id)
        if student is None:
            raise ResourceNotFoundError("User", entry.student_id)

        return StudentEntry(entry=entry, student=UserSummary.of(student))
