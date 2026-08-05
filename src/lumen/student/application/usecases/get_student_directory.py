from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.identity.application.services import IdentityQueryService
from lumen.shared.domain.ids import TutorId
from lumen.student.application.dto.student import StudentEntry
from lumen.student.domain.enums import StudentStatus
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class GetStudentDirectoryUseCase(UseCase):
    def __init__(
        self,
        tutor_student_repo: TutorStudentRepository,
        identity_query_service: IdentityQueryService,
    ) -> None:
        self.tutor_student_repo = tutor_student_repo
        self.identity_query_service = identity_query_service

    async def execute(
        self, tutor_id: TutorId, status: StudentStatus | None, page_request: PageRequest
    ) -> PageResponse[StudentEntry]:
        total = await self.tutor_student_repo.count_by_tutor(tutor_id, status)
        entries = await self.tutor_student_repo.list_by_tutor(
            tutor_id, status, page_request.limit, page_request.offset
        )
        if not entries:
            return PageResponse.of([], page_request, total)

        students = await self.identity_query_service.get_by_ids(
            [entry.student_id for entry in entries]
        )
        by_id = {student.id: student for student in students}

        content = [
            StudentEntry(entry=entry, student=by_id[entry.student_id])
            for entry in entries
            if entry.student_id in by_id
        ]
        return PageResponse.of(content, page_request, total)
