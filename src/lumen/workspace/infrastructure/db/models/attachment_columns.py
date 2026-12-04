from sqlalchemy import BigInteger, CheckConstraint, String
from sqlalchemy.orm import Mapped, mapped_column

from lumen.workspace.domain.entities.attachment import MAX_URL_LENGTH


class AttachmentColumns:
    kind: Mapped[str] = mapped_column(String(10))
    name: Mapped[str | None] = mapped_column(String(255))
    url: Mapped[str | None] = mapped_column(String(MAX_URL_LENGTH))
    s3_object_key: Mapped[str | None] = mapped_column(String(512), unique=True)
    mime_type: Mapped[str | None] = mapped_column(String(100))
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger)


def attachment_kind_check() -> CheckConstraint:
    return CheckConstraint(
        "(kind = 'FILE' AND name IS NOT NULL AND s3_object_key IS NOT NULL"
        " AND mime_type IS NOT NULL AND file_size_bytes > 0 AND url IS NULL)"
        " OR (kind = 'LINK' AND url IS NOT NULL AND s3_object_key IS NULL"
        " AND mime_type IS NULL AND file_size_bytes IS NULL)",
        name="kind_columns",
    )
