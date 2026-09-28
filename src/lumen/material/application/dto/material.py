from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.storage import PresignedUpload
from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId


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


class MaterialSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: MaterialId
    title: str
    description: str | None
    file_name: str
    mime_type: str
    file_size_bytes: int
    category_id: MaterialCategoryId | None
    created_at: AwareDatetime

    @classmethod
    def of(cls, material: Material) -> Self:
        return cls.model_validate(material)


class MaterialUpload(BaseModel):
    material: Material
    upload: PresignedUpload
