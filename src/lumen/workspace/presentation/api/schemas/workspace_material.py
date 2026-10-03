from typing import Self

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId
from lumen.workspace.application.dto import WorkspaceMaterialEntry


class AttachWorkspaceMaterialRequest(BaseSchema):
    material_id: MaterialId


class WorkspaceMaterialResponse(BaseSchema):
    id: MaterialId
    title: str
    description: str | None
    file_name: str
    mime_type: str
    file_size_bytes: int
    category_id: MaterialCategoryId | None
    created_at: UtcTimestamp
    attached_at: UtcTimestamp

    @classmethod
    def of(cls, entry: WorkspaceMaterialEntry) -> Self:
        material = entry.material
        return cls(
            id=material.id,
            title=material.title,
            description=material.description,
            file_name=material.file_name,
            mime_type=material.mime_type,
            file_size_bytes=material.file_size_bytes,
            category_id=material.category_id,
            created_at=material.created_at,
            attached_at=entry.attached_at,
        )
