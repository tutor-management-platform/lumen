from lumen.shared.domain.enums import CaseInsensitiveStrEnum


class AttachmentKind(CaseInsensitiveStrEnum):
    FILE = "FILE"
    LINK = "LINK"


class AttachmentSource(CaseInsensitiveStrEnum):
    UPLOAD = "UPLOAD"
    LIBRARY = "LIBRARY"
