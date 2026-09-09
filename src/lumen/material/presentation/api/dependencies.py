from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.storage.deps import FileStorageDep
from lumen.core.usecase import UseCase
from lumen.material.application.dto import (
    CreateMaterialCommand,
    MaterialUpload,
    UpdateMaterialCommand,
)
from lumen.material.application.usecases import (
    CreateMaterialUseCase,
    DeleteMaterialUseCase,
    GetMaterialDownloadUrlUseCase,
    GetMaterialsUseCase,
    GetMaterialUseCase,
    UpdateMaterialUseCase,
)
from lumen.material.domain.entities import Material
from lumen.material.domain.interfaces.repositories import (
    MaterialCategoryRepository,
    MaterialRepository,
)
from lumen.material.infrastructure.db.repositories import (
    SqlAlchemyMaterialCategoryRepository,
    SqlAlchemyMaterialRepository,
)
from lumen.shared.domain.ids import MaterialCategoryId, MaterialId, UserId

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_material_repository(session: SessionDep) -> MaterialRepository:
    return SqlAlchemyMaterialRepository(session)


def get_category_repository(session: SessionDep) -> MaterialCategoryRepository:
    return SqlAlchemyMaterialCategoryRepository(session)


MaterialRepositoryDep = Annotated[MaterialRepository, Depends(get_material_repository)]
CategoryRepositoryDep = Annotated[MaterialCategoryRepository, Depends(get_category_repository)]


def get_material_use_case(material_repo: MaterialRepositoryDep) -> GetMaterialUseCase:
    return GetMaterialUseCase(material_repo)


GetMaterialUseCaseDep = Annotated[
    UseCase[[UserId, MaterialId], Material],
    Depends(get_material_use_case),
]


def get_create_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    category_repo: CategoryRepositoryDep,
    storage: FileStorageDep,
) -> CreateMaterialUseCase:
    return CreateMaterialUseCase(uow, material_repo, category_repo, storage)


CreateMaterialUseCaseDep = Annotated[
    UseCase[[UserId, CreateMaterialCommand], MaterialUpload],
    Depends(get_create_material_use_case),
]


def get_materials_use_case(material_repo: MaterialRepositoryDep) -> GetMaterialsUseCase:
    return GetMaterialsUseCase(material_repo)


GetMaterialsUseCaseDep = Annotated[
    UseCase[[UserId, MaterialCategoryId | None, PageRequest], PageResponse[Material]],
    Depends(get_materials_use_case),
]


def get_update_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    category_repo: CategoryRepositoryDep,
    get_material: GetMaterialUseCaseDep,
) -> UpdateMaterialUseCase:
    return UpdateMaterialUseCase(uow, material_repo, category_repo, get_material)


UpdateMaterialUseCaseDep = Annotated[
    UseCase[[UserId, MaterialId, UpdateMaterialCommand], Material],
    Depends(get_update_material_use_case),
]


def get_delete_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    storage: FileStorageDep,
    get_material: GetMaterialUseCaseDep,
) -> DeleteMaterialUseCase:
    return DeleteMaterialUseCase(uow, material_repo, storage, get_material)


DeleteMaterialUseCaseDep = Annotated[
    UseCase[[UserId, MaterialId], None],
    Depends(get_delete_material_use_case),
]


def get_material_download_url_use_case(
    storage: FileStorageDep, get_material: GetMaterialUseCaseDep
) -> GetMaterialDownloadUrlUseCase:
    return GetMaterialDownloadUrlUseCase(storage, get_material)


GetMaterialDownloadUrlUseCaseDep = Annotated[
    UseCase[[UserId, MaterialId], str],
    Depends(get_material_download_url_use_case),
]
