from pydantic import BaseModel, ConfigDict

from lumen.core.email import EmailMessage
from lumen.identity.application.dto.user import UserSummary
from lumen.shared.domain.value_objects import Email
from lumen.student.domain.entities import StudentInvitation


class InviteStudentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email


class IssuedInvitation(BaseModel):
    invitation: StudentInvitation
    message: EmailMessage


class InvitationPreview(BaseModel):
    invitation: StudentInvitation
    tutor: UserSummary
