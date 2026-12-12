from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import LessonId, UserId


class CalendarSyncModel(Base):
    __tablename__ = "calendar_sync"

    tutor_id: Mapped[UserId] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    calendar_id: Mapped[str] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class CalendarEventModel(Base):
    __tablename__ = "calendar_event"

    lesson_id: Mapped[LessonId] = mapped_column(
        ForeignKey("lesson.id", ondelete="CASCADE"), primary_key=True
    )
    calendar_id: Mapped[str] = mapped_column(String(255))
