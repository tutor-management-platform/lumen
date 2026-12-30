from typing import Annotated

from fastapi import Depends

from lumen.core.deps import SessionDep, UowDep
from lumen.core.outbox.deps import OutboxDep
from lumen.core.storage.deps import FileStorageDep
from lumen.material.application.categories import (
    CreateMaterialCategoryUseCase,
    DeleteMaterialCategoryUseCase,
    GetMaterialCategoriesUseCase,
    GetMaterialCategoryUseCase,
    UpdateMaterialCategoryUseCase,
)
from lumen.material.application.materials import (
    CreateMaterialUseCase,
    DeleteMaterialUseCase,
    GetMaterialDownloadUrlUseCase,
    GetMaterialsByIdsUseCase,
    GetMaterialsUseCase,
    GetMaterialUseCase,
    UpdateMaterialUseCase,
)
from lumen.material.domain.ports import MaterialCategoryRepository, MaterialRepository
from lumen.material.infrastructure.repositories import (
    SqlAlchemyMaterialCategoryRepository,
    SqlAlchemyMaterialRepository,
)


def get_material_repository(session: SessionDep) -> MaterialRepository:
    return SqlAlchemyMaterialRepository(session)


def get_category_repository(session: SessionDep) -> MaterialCategoryRepository:
    return SqlAlchemyMaterialCategoryRepository(session)


MaterialRepositoryDep = Annotated[MaterialRepository, Depends(get_material_repository)]
CategoryRepositoryDep = Annotated[MaterialCategoryRepository, Depends(get_category_repository)]


def get_material_use_case(material_repo: MaterialRepositoryDep) -> GetMaterialUseCase:
    return GetMaterialUseCase(material_repo)


GetMaterialUseCaseDep = Annotated[GetMaterialUseCase, Depends(get_material_use_case)]


def get_create_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    category_repo: CategoryRepositoryDep,
    storage: FileStorageDep,
) -> CreateMaterialUseCase:
    return CreateMaterialUseCase(uow, material_repo, category_repo, storage)


CreateMaterialUseCaseDep = Annotated[CreateMaterialUseCase, Depends(get_create_material_use_case)]


def get_materials_use_case(material_repo: MaterialRepositoryDep) -> GetMaterialsUseCase:
    return GetMaterialsUseCase(material_repo)


GetMaterialsUseCaseDep = Annotated[GetMaterialsUseCase, Depends(get_materials_use_case)]


def get_materials_by_ids_use_case(
    material_repo: MaterialRepositoryDep,
) -> GetMaterialsByIdsUseCase:
    return GetMaterialsByIdsUseCase(material_repo)


GetMaterialsByIdsUseCaseDep = Annotated[
    GetMaterialsByIdsUseCase, Depends(get_materials_by_ids_use_case)
]


def get_update_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    category_repo: CategoryRepositoryDep,
    get_material: GetMaterialUseCaseDep,
) -> UpdateMaterialUseCase:
    return UpdateMaterialUseCase(uow, material_repo, category_repo, get_material)


UpdateMaterialUseCaseDep = Annotated[UpdateMaterialUseCase, Depends(get_update_material_use_case)]


def get_delete_material_use_case(
    uow: UowDep,
    material_repo: MaterialRepositoryDep,
    outbox: OutboxDep,
    get_material: GetMaterialUseCaseDep,
) -> DeleteMaterialUseCase:
    return DeleteMaterialUseCase(uow, material_repo, outbox, get_material)


DeleteMaterialUseCaseDep = Annotated[DeleteMaterialUseCase, Depends(get_delete_material_use_case)]


def get_material_download_url_use_case(
    storage: FileStorageDep, get_material: GetMaterialUseCaseDep
) -> GetMaterialDownloadUrlUseCase:
    return GetMaterialDownloadUrlUseCase(storage, get_material)


GetMaterialDownloadUrlUseCaseDep = Annotated[
    GetMaterialDownloadUrlUseCase, Depends(get_material_download_url_use_case)
]


def get_material_category_use_case(
    category_repo: CategoryRepositoryDep,
) -> GetMaterialCategoryUseCase:
    return GetMaterialCategoryUseCase(category_repo)


GetMaterialCategoryUseCaseDep = Annotated[
    GetMaterialCategoryUseCase, Depends(get_material_category_use_case)
]


def get_create_material_category_use_case(
    uow: UowDep, category_repo: CategoryRepositoryDep
) -> CreateMaterialCategoryUseCase:
    return CreateMaterialCategoryUseCase(uow, category_repo)


CreateMaterialCategoryUseCaseDep = Annotated[
    CreateMaterialCategoryUseCase, Depends(get_create_material_category_use_case)
]


def get_material_categories_use_case(
    category_repo: CategoryRepositoryDep,
) -> GetMaterialCategoriesUseCase:
    return GetMaterialCategoriesUseCase(category_repo)


GetMaterialCategoriesUseCaseDep = Annotated[
    GetMaterialCategoriesUseCase, Depends(get_material_categories_use_case)
]


def get_update_material_category_use_case(
    uow: UowDep,
    category_repo: CategoryRepositoryDep,
    get_category: GetMaterialCategoryUseCaseDep,
) -> UpdateMaterialCategoryUseCase:
    return UpdateMaterialCategoryUseCase(uow, category_repo, get_category)


UpdateMaterialCategoryUseCaseDep = Annotated[
    UpdateMaterialCategoryUseCase, Depends(get_update_material_category_use_case)
]


def get_delete_material_category_use_case(
    uow: UowDep,
    category_repo: CategoryRepositoryDep,
    get_category: GetMaterialCategoryUseCaseDep,
) -> DeleteMaterialCategoryUseCase:
    return DeleteMaterialCategoryUseCase(uow, category_repo, get_category)


DeleteMaterialCategoryUseCaseDep = Annotated[
    DeleteMaterialCategoryUseCase, Depends(get_delete_material_category_use_case)
]
