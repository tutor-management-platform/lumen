from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.core.usecase import UseCase
from lumen.material.domain.material import Material
from lumen.material.domain.ports import MaterialCategoryRepository, MaterialRepository
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId
from lumen.shared.pagination import PageRequest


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


class CreateMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        category_repo: MaterialCategoryRepository,
        storage: FileStorage,
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.category_repo = category_repo
        self.storage = storage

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


class GetMaterialUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> Material:
        material = await self.material_repo.get_by_id(material_id)
        if material is None or material.tutor_id != tutor_id:
            raise ResourceNotFoundError("Material", material_id)

        return material


class GetMaterialsUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(
        self,
        tutor_id: UserId,
        category_id: MaterialCategoryId | None,
        page_request: PageRequest,
    ) -> PageResponse[Material]:
        total = await self.material_repo.count_by_tutor(tutor_id, category_id)
        materials = await self.material_repo.list_by_tutor(
            tutor_id, category_id, page_request.limit, page_request.offset
        )
        return PageResponse.of(materials, page_request, total)


class GetMaterialsByIdsUseCase:
    def __init__(self, material_repo: MaterialRepository) -> None:
        self.material_repo = material_repo

    async def __call__(self, tutor_id: UserId, material_ids: list[MaterialId]) -> list[Material]:
        materials = await self.material_repo.get_by_ids(tutor_id, material_ids)
        by_id = {material.id: material for material in materials}
        return [by_id[material_id] for material_id in material_ids if material_id in by_id]


class GetMaterialDownloadUrlUseCase:
    def __init__(
        self,
        storage: FileStorage,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.storage = storage
        self.get_material = get_material

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> str:
        material = await self.get_material(tutor_id, material_id)
        return await self.storage.generate_presigned_download_url(
            material.s3_object_key, material.file_name
        )


class UpdateMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        category_repo: MaterialCategoryRepository,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.category_repo = category_repo
        self.get_material = get_material

    async def __call__(
        self, tutor_id: UserId, material_id: MaterialId, command: UpdateMaterialCommand
    ) -> Material:
        material = await self.get_material(tutor_id, material_id)

        if command.category_id is not None and not await self.category_repo.exists(
            tutor_id, command.category_id
        ):
            raise ResourceNotFoundError("Material category", command.category_id)

        changes = command.model_dump(exclude_unset=True)
        material.update(
            title=changes.get("title") or material.title,
            description=changes.get("description", material.description),
            category_id=changes.get("category_id", material.category_id),
        )
        await self.material_repo.update(material)
        await self.uow.commit()

        return material


class DeleteMaterialUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        material_repo: MaterialRepository,
        storage: FileStorage,
        get_material: UseCase[[UserId, MaterialId], Material],
    ) -> None:
        self.uow = uow
        self.material_repo = material_repo
        self.storage = storage
        self.get_material = get_material

    async def __call__(self, tutor_id: UserId, material_id: MaterialId) -> None:
        material = await self.get_material(tutor_id, material_id)

        await self.storage.delete_object(material.s3_object_key)
        await self.material_repo.delete(material_id)
        await self.uow.commit()
