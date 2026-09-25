from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class HomeworkStatus(CaseInsensitiveStrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
