from pydantic import ConfigDict, Field, field_validator
from uuid6 import uuid7

from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId
from lumen.shared.domain.mixins import TimestampMixin, VersionMixin, utcnow


class Material(TimestampMixin, VersionMixin):
    model_config = ConfigDict(
        from_attributes=True, str_strip_whitespace=True, validate_assignment=True
    )

    id: MaterialId = Field(default_factory=lambda: MaterialId(uuid7()))
    tutor_id: UserId
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)
    s3_object_key: str = Field(min_length=1, max_length=512)
    category_id: MaterialCategoryId | None = None

    @field_validator("description")
    @classmethod
    def blank_description_is_absent(cls, value: str | None) -> str | None:
        return value or None

    def update(
        self, title: str, description: str | None, category_id: MaterialCategoryId | None
    ) -> None:
        self.title = title
        self.description = description
        self.category_id = category_id
        self.updated_at = utcnow()
