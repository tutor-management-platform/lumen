from typing import Self

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import StudentInvitationId
from lumen.shared.domain.value_objects import Email
from lumen.student.application.dto import InvitationPreview, InviteStudentCommand
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus


class InviteStudentRequest(BaseSchema):
    email: Email

    def to_command(self) -> InviteStudentCommand:
        return InviteStudentCommand(email=self.email)


class InvitationResponse(BaseSchema):
    id: StudentInvitationId
    email: Email
    status: InvitationStatus
    expired: bool
    expires_at: UtcTimestamp
    last_sent_at: UtcTimestamp | None
    send_failed_at: UtcTimestamp | None
    created_at: UtcTimestamp

    @classmethod
    def of(cls, invitation: StudentInvitation) -> Self:
        return cls(
            id=invitation.id,
            email=invitation.email,
            status=invitation.status,
            expired=invitation.is_expired,
            expires_at=invitation.expires_at,
            last_sent_at=invitation.last_sent_at,
            send_failed_at=invitation.send_failed_at,
            created_at=invitation.created_at,
        )


class InvitationPreviewResponse(BaseSchema):
    tutor_name: str
    tutor_photo_url: str | None
    email: Email
    status: InvitationStatus
    expired: bool
    expires_at: UtcTimestamp

    @classmethod
    def of(cls, preview: InvitationPreview) -> Self:
        invitation = preview.invitation
        return cls(
            tutor_name=preview.tutor.full_name,
            tutor_photo_url=preview.tutor.photo_url,
            email=invitation.email,
            status=invitation.status,
            expired=invitation.is_expired,
            expires_at=invitation.expires_at,
        )
