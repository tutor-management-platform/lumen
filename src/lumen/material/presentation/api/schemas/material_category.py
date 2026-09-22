from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.material.application.dto import (
    CreateMaterialCategoryCommand,
    UpdateMaterialCategoryCommand,
)
from lumen.material.domain.enums import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId


class CreateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE

    def to_command(self) -> CreateMaterialCategoryCommand:
        return CreateMaterialCategoryCommand(name=self.name, color=self.color)


class UpdateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: MaterialCategoryColor | None = None

    def to_command(self) -> UpdateMaterialCategoryCommand:
        return UpdateMaterialCategoryCommand(**self.model_dump(exclude_unset=True))


class MaterialCategoryResponse(BaseSchema):
    id: MaterialCategoryId
    name: str
    color: MaterialCategoryColor
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
