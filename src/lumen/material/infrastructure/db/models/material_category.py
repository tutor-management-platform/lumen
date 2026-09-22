from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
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
from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId, UserId


class MaterialCategoryModel(Base):
    __tablename__ = "material_category"
    __table_args__ = (
        UniqueConstraint("tutor_id", "id"),
        CheckConstraint(
            "color IN ({})".format(
                ", ".join(f"'{color.value}'" for color in MaterialCategoryColor)
            ),
            name="color",
        ),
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
    color: Mapped[str] = mapped_column(String(20), server_default=text("'SLATE'"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
