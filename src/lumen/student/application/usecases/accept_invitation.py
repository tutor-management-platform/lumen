from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import AccessDeniedError, ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.identity.application.dto.user import UserSummary
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId
from lumen.student.application.dto.student import StudentEntry
from lumen.student.domain.entities import TutorStudent, hash_token
from lumen.student.domain.interfaces.repositories import (
    StudentInvitationRepository,
    TutorStudentRepository,
)


class AcceptInvitationUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo

    async def __call__(self, student_id: UserId, token: str) -> StudentEntry:
        invitation = await self.invitation_repo.get_by_token_hash(hash_token(token))
        if invitation is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        student = await self.user_repo.get_by_id(student_id)
        if student is None or student.email != invitation.email:
            raise AccessDeniedError("The invitation was sent to another address")

        if await self.tutor_student_repo.exists(
            tutor_id=invitation.tutor_id, student_id=student_id
        ):
            raise ResourceAlreadyExistsError("TutorStudent", student_id)

        invitation.accept()
        entry = TutorStudent(tutor_id=invitation.tutor_id, student_id=student_id)
        await self.invitation_repo.update(invitation)
        await self.tutor_student_repo.create(entry)
        await self.uow.commit()

        return StudentEntry(entry=entry, student=UserSummary.of(student))
