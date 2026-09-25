from pydantic import ConfigDict, Field
from uuid6 import uuid7

from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId, UserId
from lumen.shared.domain.mixins import TimestampMixin, utcnow


class MaterialCategory(TimestampMixin):
    model_config = ConfigDict(
        from_attributes=True, str_strip_whitespace=True, validate_assignment=True
    )

    id: MaterialCategoryId = Field(default_factory=lambda: MaterialCategoryId(uuid7()))
    tutor_id: UserId
    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE

    def update(self, name: str, color: MaterialCategoryColor) -> None:
        self.name = name
        self.color = color
        self.updated_at = utcnow()
