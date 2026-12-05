from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.student.domain.entities import StudentInvitation
from lumen.student.domain.enums import InvitationStatus
from lumen.student.infrastructure.db.models import StudentInvitationModel


class StudentInvitationMapper(BaseMapper[StudentInvitation, StudentInvitationModel]):
    def __init__(self) -> None:
        super().__init__(StudentInvitation, StudentInvitationModel)

    def to_domain(self, model: StudentInvitationModel) -> StudentInvitation:
        return StudentInvitation(
            id=model.id,
            tutor_id=model.tutor_id,
            email=model.email,
            token_hash=model.token_hash,
            status=InvitationStatus(model.status),
            expires_at=model.expires_at,
            last_sent_at=model.last_sent_at,
            send_failed_at=model.send_failed_at,
            responded_at=model.responded_at,
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: StudentInvitation) -> dict[str, Any]:
        return super().to_dict(entity) | {"status": entity.status.value}


student_invitation_mapper = StudentInvitationMapper()
