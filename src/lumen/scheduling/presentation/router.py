from fastapi import APIRouter

from lumen.scheduling.presentation.v1 import router as lesson_router
from lumen.scheduling.presentation.v1 import workspace_router

router = APIRouter()
router.include_router(lesson_router)
router.include_router(workspace_router)
