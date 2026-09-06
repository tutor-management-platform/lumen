from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class MaterialCategoryModel(Base):
    __tablename__ = "material_category"
    __table_args__ = (
        UniqueConstraint("tutor_id", "id"),
        Index(
            "uq_material_category_tutor_id_lower_name",
            "tutor_id",
            func.lower(column("name")),
            unique=True,
        ),
    )

    id: Mapped[MaterialCategoryId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    name: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
