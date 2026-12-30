from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import (
    LessonId,
    LessonSeriesId,
    TutorStudentId,
    UserId,
    WorkspaceId,
)

LESSON_PERIOD = (
    "tsrange(timezone('UTC', scheduled_start), "
    "timezone('UTC', scheduled_start) + duration_minutes * interval '1 minute')"
)


class LessonSeriesModel(Base):
    __tablename__ = "lesson_series"
    __table_args__ = (CheckConstraint("duration_minutes > 0", name="duration_minutes"),)

    id: Mapped[LessonSeriesId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    workspace_id: Mapped[WorkspaceId | None] = mapped_column(
        ForeignKey("workspace.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    meeting_url: Mapped[str | None] = mapped_column(Text)
    rrule: Mapped[str] = mapped_column(Text)
    dtstart: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    timezone: Mapped[str] = mapped_column(String(50))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class LessonModel(Base):
    __tablename__ = "lesson"
    __table_args__ = (
        CheckConstraint("status IN ('SCHEDULED', 'COMPLETED', 'CANCELLED')", name="status"),
        CheckConstraint("duration_minutes > 0", name="duration_minutes"),
        CheckConstraint("meeting_platform IN ('GOOGLE_MEET', 'ZOOM')", name="meeting_platform"),
        Index(None, "tutor_id", "scheduled_start"),
        Index(None, "workspace_id", "scheduled_start"),
    )

    id: Mapped[LessonId] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    workspace_id: Mapped[WorkspaceId | None] = mapped_column(
        ForeignKey("workspace.id", ondelete="SET NULL")
    )
    series_id: Mapped[LessonSeriesId | None] = mapped_column(
        ForeignKey("lesson_series.id", ondelete="SET NULL"), index=True
    )
    is_series_exception: Mapped[bool] = mapped_column(server_default=text("false"))
    title: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    meeting_url: Mapped[str | None] = mapped_column(Text)
    meeting_platform: Mapped[str | None] = mapped_column(String(20))
    meeting_id: Mapped[str | None] = mapped_column(String(255))
    scheduled_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    duration_minutes: Mapped[int] = mapped_column(Integer)
    price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20), server_default=text("'SCHEDULED'"))
    chargeable: Mapped[bool] = mapped_column(server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class LessonAbsenceModel(Base):
    __tablename__ = "lesson_absence"

    lesson_id: Mapped[LessonId] = mapped_column(
        ForeignKey("lesson.id", ondelete="CASCADE"), primary_key=True
    )
    tutor_student_id: Mapped[TutorStudentId] = mapped_column(
        ForeignKey("tutor_student.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    chargeable: Mapped[bool]
    notified: Mapped[bool]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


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


class CalendarSeriesEventModel(Base):
    __tablename__ = "calendar_series_event"

    series_id: Mapped[LessonSeriesId] = mapped_column(
        ForeignKey("lesson_series.id", ondelete="CASCADE"), primary_key=True
    )
    calendar_id: Mapped[str] = mapped_column(String(255))
