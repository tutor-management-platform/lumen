from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class SubmissionStatus(CaseInsensitiveStrEnum):
    DRAFT = "DRAFT"
    SUBMITTED_ON_TIME = "SUBMITTED_ON_TIME"
    SUBMITTED_LATE = "SUBMITTED_LATE"
    REVIEWED = "REVIEWED"
