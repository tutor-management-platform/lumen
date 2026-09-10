from fastapi import APIRouter

from lumen.material.presentation.api.endpoints import material, material_category

router = APIRouter()
router.include_router(material.router)
router.include_router(material_category.router)
