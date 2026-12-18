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
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import UserId


class UserModel(Base):
    __tablename__ = "user"
    __table_args__ = (
        CheckConstraint("role IN ('TUTOR', 'STUDENT')", name="role"),
        Index("uq_user_lower_email", func.lower(column("email")), unique=True),
    )

    id: Mapped[UserId] = mapped_column(primary_key=True, server_default=text("gen_random_uuid()"))
    email: Mapped[str] = mapped_column(String(255))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str | None] = mapped_column(String(30))
    avatar_key: Mapped[str | None] = mapped_column(String(512))
    bio: Mapped[str | None] = mapped_column(Text)
    role: Mapped[str] = mapped_column(String(10))
    timezone: Mapped[str] = mapped_column(String(50), server_default=text("'Europe/Warsaw'"))
    locale: Mapped[str] = mapped_column(String(10), server_default=text("'en'"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deactivated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    token_version: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class TutorProfileModel(Base):
    __tablename__ = "tutor_profile"

    user_id: Mapped[UserId] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    default_lesson_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'PLN'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
