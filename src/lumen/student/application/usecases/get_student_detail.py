from lumen.core.errors import ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.services import IdentityQueryService
from lumen.shared.domain.ids import TutorId, TutorStudentId
from lumen.student.application.dto.student import StudentEntry
from lumen.student.application.usecases.ownership import load_owned_entry
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class GetStudentDetailUseCase(UseCase):
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        identity_query_service: IdentityQueryService,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.identity_query_service = identity_query_service

    async def execute(self, tutor_id: TutorId, tutor_student_id: TutorStudentId) -> StudentEntry:
        entry = await load_owned_entry(self.tutor_student_repo, tutor_id, tutor_student_id)

        student = await self.identity_query_service.get_by_id(entry.student_id)
        if student is None:
            raise ResourceNotFoundError("User", entry.student_id)

        return StudentEntry(entry=entry, student=student)
