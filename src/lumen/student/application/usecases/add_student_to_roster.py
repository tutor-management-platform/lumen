from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.core.usecase import UseCase
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.application.services import IdentityQueryService
from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import StudentId, TutorId
from lumen.student.application.dto.student import AddStudentCommand, StudentEntry
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.interfaces.repositories import TutorStudentRepository


class AddStudentToRosterUseCase(UseCase):
    def __init__(
        self,
        uow: UnitOfWork,
        tutor_student_repo: TutorStudentRepository,
        identity_query_service: IdentityQueryService,
    ) -> None:
        self.uow = uow
        self.tutor_student_repo = tutor_student_repo
        self.identity_query_service = identity_query_service

    async def execute(self, tutor_id: TutorId, command: AddStudentCommand) -> StudentEntry:
        student = await self._resolve(command)

        if student.role is not Role.STUDENT:
            raise InvalidInputError("User is not a student")

        student_id = StudentId(student.id)
        if student_id == tutor_id:
            raise InvalidInputError("Cannot add yourself as a student")

        if await self.tutor_student_repo.exists(tutor_id, student_id):
            raise ResourceAlreadyExistsError("TutorStudent", student.id)

        entry = TutorStudent(tutor_id=tutor_id, student_id=student_id)
        await self.tutor_student_repo.create(entry)
        await self.uow.commit()

        return StudentEntry(entry=entry, student=student)

    async def _resolve(self, command: AddStudentCommand) -> UserSummary:
        if command.student_id is not None:
            student = await self.identity_query_service.get_by_id(command.student_id)
            if student is None:
                raise ResourceNotFoundError("User", command.student_id)
            return student

        if command.email is not None:
            student = await self.identity_query_service.get_by_email(command.email)
            if student is None:
                raise ResourceNotFoundError("User", command.email)
            return student

        raise InvalidInputError("Either studentId or email must be provided")
