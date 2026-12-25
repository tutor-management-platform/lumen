from pydantic import BaseModel, ConfigDict

from lumen.core.db.uow import UnitOfWork
from lumen.core.email import EmailSender
from lumen.core.errors import (
    AccessDeniedError,
    ExternalServiceError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.core.outbox import Outbox
from lumen.core.schemas.pagination import PageResponse
from lumen.identity.application.users import UserSummary
from lumen.identity.domain.ports import UserRepository
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.shared.domain.value_objects import Email
from lumen.shared.pagination import PageRequest
from lumen.student.application.emails import issue_invitation_email
from lumen.student.application.students import StudentEntry
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation, hash_token
from lumen.student.domain.ports import StudentInvitationRepository, TutorStudentRepository
from lumen.student.domain.student import TutorStudent


class InviteStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email


class SendInvitationEmail(BaseModel):
    pass


class InvitationPreview(BaseModel):
    invitation: StudentInvitation
    tutor: UserSummary


class InviteStudentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        tutor_student_repo: TutorStudentRepository,
        user_repo: UserRepository,
        outbox: Outbox,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.tutor_student_repo = tutor_student_repo
        self.user_repo = user_repo
        self.outbox = outbox

    async def __call__(self, tutor_id: UserId, command: InviteStudentCommand) -> StudentInvitation:
        student = await self.user_repo.get_by_email(command.email)
        if student is not None and await self.tutor_student_repo.exists(
            tutor_id=tutor_id, student_id=UserId(student.id)
        ):
            raise ResourceAlreadyExistsError("TutorStudent", command.email)

        invitation = await self.invitation_repo.get_pending(tutor_id, command.email)
        if invitation is None:
            invitation = StudentInvitation.issue(tutor_id, command.email)
            await self.invitation_repo.create(invitation)
        else:
            invitation.renew()
            await self.invitation_repo.update(invitation)
        await self.outbox.enqueue(invitation.id, SendInvitationEmail())
        await self.uow.commit()
        return invitation


class SendInvitationEmailUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        invitation_repo: StudentInvitationRepository,
        user_repo: UserRepository,
        email_sender: EmailSender,
        frontend_url: str,
    ) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo
        self.user_repo = user_repo
        self.email_sender = email_sender
        self.frontend_url = frontend_url

    async def __call__(self, invitation_id: StudentInvitationId, last_attempt: bool) -> None:
        invitation = await self.invitation_repo.get_by_id(invitation_id)
        if invitation is None or not invitation.is_open:
            return

        tutor = await self.user_repo.get_by_id(invitation.tutor_id)
        if tutor is None:
            return

        token = invitation.new_link()
        message = issue_invitation_email(invitation, token, tutor.full_name, self.frontend_url)
        try:
            await self.email_sender.send(message)
        except ExternalServiceError:
            if last_attempt:
                invitation.mark_send_failed()
                await self.invitation_repo.update(invitation)
                await self.uow.commit()
            raise

        invitation.mark_sent()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()


class GetInvitationsUseCase:
    def __init__(self, invitation_repo: StudentInvitationRepository) -> None:
        self.invitation_repo = invitation_repo

    async def __call__(
        self, tutor_id: UserId, status: InvitationStatus | None, page_request: PageRequest
    ) -> PageResponse[StudentInvitation]:
        total = await self.invitation_repo.count_by_tutor(tutor_id, status)
        invitations = await self.invitation_repo.list_by_tutor(
            tutor_id, status, page_request.limit, page_request.offset
        )
        return PageResponse.of(invitations, page_request, total)


class GetInvitationPreviewUseCase:
    def __init__(
        self, invitation_repo: StudentInvitationRepository, user_repo: UserRepository
    ) -> None:
        self.invitation_repo = invitation_repo
        self.user_repo = user_repo

    async def __call__(self, token: str) -> InvitationPreview:
        invitation = await self.invitation_repo.get_by_token_hash(hash_token(token))
        if invitation is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        tutor = await self.user_repo.get_by_id(invitation.tutor_id)
        if tutor is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        return InvitationPreview(invitation=invitation, tutor=UserSummary.of(tutor))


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


class DeclineInvitationUseCase:
    def __init__(self, uow: UnitOfWork, invitation_repo: StudentInvitationRepository) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo

    async def __call__(self, token: str) -> None:
        invitation = await self.invitation_repo.get_by_token_hash(hash_token(token))
        if invitation is None:
            raise ResourceNotFoundError("StudentInvitation", "token")

        invitation.decline()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()


class RevokeInvitationUseCase:
    def __init__(self, uow: UnitOfWork, invitation_repo: StudentInvitationRepository) -> None:
        self.uow = uow
        self.invitation_repo = invitation_repo

    async def __call__(self, tutor_id: UserId, invitation_id: StudentInvitationId) -> None:
        invitation = await self.invitation_repo.get_by_id(invitation_id)
        if invitation is None or invitation.tutor_id != tutor_id:
            raise ResourceNotFoundError("StudentInvitation", invitation_id)

        invitation.revoke()
        await self.invitation_repo.update(invitation)
        await self.uow.commit()
