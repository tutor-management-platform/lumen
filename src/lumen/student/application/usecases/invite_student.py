from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceAlreadyExistsError, ResourceNotFoundError
from lumen.identity.domain.interfaces.repositories import UserRepository
from lumen.shared.domain.ids import UserId
from lumen.student.application.dto.invitation import InviteStudentCommand, IssuedInvitation
from lumen.student.application.emails import issue_invitation_email
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.interfaces.repositories import (
    StudentInvitationRepository,
    TutorStudentRepository,
)


class InviteStudentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
        frontend_url: str,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo
        self.frontend_url = frontend_url

    async def __call__(self, tutor_id: UserId, command: InviteStudentCommand) -> IssuedInvitation:
        tutor = await self.user_repo.get_by_id(tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("User", tutor_id)

        student = await self.user_repo.get_by_email(command.email)
        if student is not None and await self.tutor_student_repo.exists(
            tutor_id=tutor_id, student_id=UserId(student.id)
        ):
            raise ResourceAlreadyExistsError("TutorStudent", command.email)

        invitation = await self.invitation_repo.get_pending(tutor_id, command.email)
        if invitation is None:
            invitation, token = StudentInvitation.issue(tutor_id, command.email)
            await self.invitation_repo.create(invitation)
        else:
            token = invitation.reissue()
            await self.invitation_repo.update(invitation)
        await self.uow.commit()

        message = issue_invitation_email(invitation, token, tutor.full_name, self.frontend_url)
        return IssuedInvitation(invitation=invitation, message=message)
