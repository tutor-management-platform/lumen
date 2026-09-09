from pydantic import BaseModel, ConfigDict, Field

from lumen.core.storage import PresignedUpload
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import MaterialCategoryId


class CreateMaterialCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)
    category_id: MaterialCategoryId | None = None


class UpdateMaterialCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    category_id: MaterialCategoryId | None = None


class MaterialUpload(BaseModel):
    material: Material
    upload: PresignedUpload
