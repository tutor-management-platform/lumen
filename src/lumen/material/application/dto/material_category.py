from pydantic import BaseModel, ConfigDict, Field

from lumen.material.domain.enums import MaterialCategoryColor


class CreateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE


class UpdateMaterialCategoryCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=100)
    color: MaterialCategoryColor | None = None
