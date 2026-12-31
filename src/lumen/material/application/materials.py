from dataclasses import dataclass
from typing import Self

from pydantic import MISSING, AwareDatetime, BaseModel, ConfigDict, Field
from uuid6 import uuid7

from lumen.core.db.uow import UnitOfWork
from lumen.core.outbox import Outbox
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.core.storage.outbox import DeleteStoredFile
from lumen.material.domain.material import Material
from lumen.material.domain.ports import MaterialCategoryRepository, MaterialRepository
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest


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

    title: str | MISSING = Field(default=MISSING, min_length=1, max_length=255)
    description: str | MISSING | None = MISSING
    category_id: MaterialCategoryId | MISSING | None = MISSING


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
    def of(cls, material: Material, *, with_category: bool = True) -> Self:
        summary = cls.model_validate(material)
        if not with_category:
            summary.category_id = None
        return summary


class MaterialUpload(BaseModel):
    material: Material
    upload: PresignedUpload


@dataclass(frozen=True, slots=True)
class CreateMaterialUseCase:
    uow: UnitOfWork
    material_repo: MaterialRepository
    category_repo: MaterialCategoryRepository
    storage: FileStorage

    async def __call__(self, tutor_id: UserId, command: CreateMaterialCommand) -> MaterialUpload:
        if command.category_id is not None and not await self.category_repo.exists(
            tutor_id, command.category_id
        ):
            raise ResourceNotFoundError("Material category", command.category_id)

        upload = await self.storage.generate_presigned_upload_url(
            f"materials/{tutor_id}",
            command.file_name,
            command.mime_type,
            command.file_size_bytes,
        )
        material = Material(
            tutor_id=tutor_id,
            title=command.title,
            description=command.description,
            file_name=command.file_name,
            mime_type=command.mime_type,
            file_size_bytes=command.file_size_bytes,
            s3_object_key=upload.key,
            category_id=command.category_id,
        )
        await self.material_repo.create(material)
        await self.uow.commit()

        return MaterialUpload(material=material, upload=upload)


@dataclass(frozen=True, slots=True)
class GetMaterialUseCase:
    material_repo: MaterialRepository

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> Material:
        return await self.material_repo.get_for_tutor(tutor_id, material_id)


@dataclass(frozen=True, slots=True)
class GetMaterialsUseCase:
    material_repo: MaterialRepository

    async def __call__(
        self,
        tutor_id: UserId,
        category_id: MaterialCategoryId | None,
        page_request: PageRequest,
    ) -> Page[Material]:
        return await self.material_repo.list_for_tutor(tutor_id, category_id, page_request)


@dataclass(frozen=True, slots=True)
class GetMaterialsByIdsUseCase:
    material_repo: MaterialRepository

    async def __call__(self, tutor_id: UserId, material_ids: list[MaterialId]) -> list[Material]:
        materials = await self.material_repo.get_by_ids(tutor_id, material_ids)
        by_id = {material.id: material for material in materials}
        return [by_id[material_id] for material_id in material_ids if material_id in by_id]


@dataclass(frozen=True, slots=True)
class GetMaterialDownloadUrlUseCase:
    storage: FileStorage
    get_material: GetMaterialUseCase

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> str:
        material = await self.get_material(tutor_id, material_id)
        return await self.storage.generate_presigned_download_url(
            material.s3_object_key, material.file_name
        )


@dataclass(frozen=True, slots=True)
class UpdateMaterialUseCase:
    uow: UnitOfWork
    material_repo: MaterialRepository
    category_repo: MaterialCategoryRepository
    get_material: GetMaterialUseCase

    async def __call__(
        self, tutor_id: UserId, material_id: MaterialId, command: UpdateMaterialCommand
    ) -> Material:
        material = await self.get_material(tutor_id, material_id)

        if (
            command.category_id is not MISSING
            and command.category_id is not None
            and not await self.category_repo.exists(tutor_id, command.category_id)
        ):
            raise ResourceNotFoundError("Material category", command.category_id)

        material.update(
            title=command.title if command.title is not MISSING else material.title,
            description=command.description
            if command.description is not MISSING
            else material.description,
            category_id=command.category_id
            if command.category_id is not MISSING
            else material.category_id,
        )
        await self.material_repo.update(material)
        await self.uow.commit()

        return material


@dataclass(frozen=True, slots=True)
class DeleteMaterialUseCase:
    uow: UnitOfWork
    material_repo: MaterialRepository
    outbox: Outbox
    get_material: GetMaterialUseCase

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> None:
        material = await self.get_material(tutor_id, material_id)

        await self.material_repo.delete(material_id)
        await self.outbox.enqueue(uuid7(), DeleteStoredFile(key=material.s3_object_key))
        await self.uow.commit()
