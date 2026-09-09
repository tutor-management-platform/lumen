from fastapi import APIRouter

from lumen.material.presentation.api.endpoints import material

router = APIRouter()
router.include_router(material.router)
