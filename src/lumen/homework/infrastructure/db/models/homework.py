from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from lumen.core.db.base import Base
from lumen.shared.domain.ids import HomeworkId, TutorStudentId


class HomeworkModel(Base):
    __tablename__ = "homework"
    __table_args__ = (
        CheckConstraint("status IN ('TODO', 'IN_PROGRESS', 'COMPLETED')", name="status"),
    )

    id: Mapped[HomeworkId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_student_id: Mapped[TutorStudentId] = mapped_column(
        ForeignKey("tutor_student.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'TODO'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
