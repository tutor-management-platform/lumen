from fastapi import APIRouter

from lumen.workspace.presentation.api.endpoints import workspace

router = APIRouter()
router.include_router(workspace.router)
