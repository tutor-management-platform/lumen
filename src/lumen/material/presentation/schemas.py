from typing import Self

from pydantic import MISSING, ConfigDict, Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.material.application.categories import (
    CreateMaterialCategoryCommand,
    UpdateMaterialCategoryCommand,
)
from lumen.material.application.materials import (
    CreateMaterialCommand,
    MaterialUpload,
    UpdateMaterialCommand,
)
from lumen.material.domain.category import MaterialCategoryColor
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId


class CreateMaterialRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    file_name: str = Field(min_length=1, max_length=255)
    mime_type: str = Field(min_length=1, max_length=100)
    file_size_bytes: int = Field(gt=0)
    category_id: MaterialCategoryId | None = None

    def to_command(self) -> CreateMaterialCommand:
        return CreateMaterialCommand(
            title=self.title,
            description=self.description,
            file_name=self.file_name,
            mime_type=self.mime_type,
            file_size_bytes=self.file_size_bytes,
            category_id=self.category_id,
        )


class UpdateMaterialRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | MISSING = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING | None = MISSING
    category_id: MaterialCategoryId | MISSING | None = MISSING

    def to_command(self) -> UpdateMaterialCommand:
        return UpdateMaterialCommand(
            title=self.title, description=self.description, category_id=self.category_id
        )


class MaterialSummaryResponse(BaseSchema):
    id: MaterialId
    title: str
    description: str | None
    file_name: str
    mime_type: str
    file_size_bytes: int
    category_id: MaterialCategoryId | None
    created_at: UtcTimestamp


class MaterialResponse(BaseSchema):
    id: MaterialId
    tutor_id: UserId
    title: str
    description: str | None
    file_name: str
    mime_type: str
    file_size_bytes: int
    category_id: MaterialCategoryId | None
    created_at: UtcTimestamp
    updated_at: UtcTimestamp


class UploadTargetResponse(BaseSchema):
    url: str
    required_headers: dict[str, str]
    expires_at: UtcTimestamp


class MaterialUploadResponse(BaseSchema):
    material: MaterialResponse
    upload: UploadTargetResponse

    @classmethod
    def of(cls, created: MaterialUpload) -> Self:
        return cls(
            material=MaterialResponse.model_validate(created.material),
            upload=UploadTargetResponse.model_validate(created.upload),
        )


class MaterialDownloadResponse(BaseSchema):
    url: str


class CreateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=100)
    color: MaterialCategoryColor = MaterialCategoryColor.SLATE

    def to_command(self) -> CreateMaterialCategoryCommand:
        return CreateMaterialCategoryCommand(name=self.name, color=self.color)


class UpdateMaterialCategoryRequest(BaseSchema):
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | MISSING = Field(default=MISSING, min_length=1, max_length=100)
    color: MaterialCategoryColor | MISSING = MISSING

    def to_command(self) -> UpdateMaterialCategoryCommand:
        return UpdateMaterialCategoryCommand(name=self.name, color=self.color)


class MaterialCategoryResponse(BaseSchema):
    id: MaterialCategoryId
    name: str
    color: MaterialCategoryColor
    created_at: UtcTimestamp
    updated_at: UtcTimestamp
