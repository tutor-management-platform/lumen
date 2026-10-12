from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, text
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.workspace.infrastructure.db.models.attachment_columns import (
    AttachmentColumns,
    attachment_kind_check,
)


class HomeworkAttachmentModel(AttachmentColumns, Base):
    __tablename__ = "homework_attachment"
    __table_args__ = (attachment_kind_check(),)

    id: Mapped[HomeworkAttachmentId] = mapped_column(primary_key=True)
    homework_id: Mapped[HomeworkId] = mapped_column(
        ForeignKey("homework.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class HomeworkMaterialModel(Base):
    __tablename__ = "homework_material"

    homework_id: Mapped[HomeworkId] = mapped_column(
        ForeignKey("homework.id", ondelete="CASCADE"), primary_key=True
    )
    material_id: Mapped[MaterialId] = mapped_column(
        ForeignKey("material.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    attached_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
