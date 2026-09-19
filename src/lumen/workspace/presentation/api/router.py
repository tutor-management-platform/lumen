from fastapi import APIRouter

from lumen.workspace.presentation.api.endpoints import homework, workspace

router = APIRouter()
router.include_router(workspace.router)
router.include_router(homework.router)
