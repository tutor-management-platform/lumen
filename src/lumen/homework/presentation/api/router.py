from fastapi import APIRouter

from lumen.homework.presentation.api.endpoints import homework

router = APIRouter()
router.include_router(homework.router)
