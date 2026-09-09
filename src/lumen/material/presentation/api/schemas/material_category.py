from pydantic import ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.material.application.dto import (
    CreateMaterialCategoryCommand,
    UpdateMaterialCategoryCommand,
)
from lumen.shared.domain.ids import MaterialCategoryId


class CreateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)

    def to_command(self) -> CreateMaterialCategoryCommand:
        return CreateMaterialCategoryCommand(name=self.name)


class UpdateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)

    def to_command(self) -> UpdateMaterialCategoryCommand:
        return UpdateMaterialCategoryCommand(name=self.name)


class MaterialCategoryResponse(BaseSchema):
    id: MaterialCategoryId
    name: str
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
