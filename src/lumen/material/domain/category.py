from pydantic import ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import MaterialCategoryId, UserId
from lumen.shared.domain.mixins import TimestampMixin, VersionMixin, utcnow


class MaterialCategoryColor(CaseInsensitiveStrEnum):
    SLATE = "SLATE"
    RED = "RED"
    AMBER = "AMBER"
    GREEN = "GREEN"
    TEAL = "TEAL"
    BLUE = "BLUE"
    VIOLET = "VIOLET"
    PINK = "PINK"


class MaterialCategory(TimestampMixin, VersionMixin):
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
