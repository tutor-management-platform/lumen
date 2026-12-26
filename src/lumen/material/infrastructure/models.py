from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    column,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from lumen.core.db.base import Base
from lumen.core.db.versioning import VersionColumn
from lumen.material.domain.category import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId


class MaterialModel(VersionColumn, Base):
    __tablename__ = "material"
    __table_args__ = (
        ForeignKeyConstraint(["tutor_id"], ["user.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(
            ["tutor_id", "category_id"],
            ["material_category.tutor_id", "material_category.id"],
            name="fk_material_tutor_id_category_id",
            ondelete="SET NULL (category_id)",
        ),
        CheckConstraint("file_size_bytes > 0", name="file_size_bytes"),
        Index(None, "tutor_id"),
    )

    id: Mapped[MaterialId] = mapped_column(
        primary_key=True, server_default=text("gen_random_uuid()")
    )
    tutor_id: Mapped[UserId] = mapped_column()
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    file_name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    file_size_bytes: Mapped[int] = mapped_column(BigInteger)
    s3_object_key: Mapped[str] = mapped_column(String(512))
    category_id: Mapped[MaterialCategoryId | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class MaterialCategoryModel(VersionColumn, Base):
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
