from fastapi import APIRouter

from lumen.scheduling.presentation.api.endpoints import lesson

router = APIRouter()
router.include_router(lesson.router)
