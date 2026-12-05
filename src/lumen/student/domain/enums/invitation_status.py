from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class InvitationStatus(CaseInsensitiveStrEnum):
    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    DECLINED = "DECLINED"
    REVOKED = "REVOKED"
