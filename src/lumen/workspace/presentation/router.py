from fastapi import APIRouter

from lumen.workspace.presentation.v1.homework import (
    attachment_router,
    homework_router,
    review_router,
    submission_router,
)
from lumen.workspace.presentation.v1.workspace import router as workspace_router

router = APIRouter()
router.include_router(workspace_router)
router.include_router(homework_router)
router.include_router(attachment_router)
router.include_router(submission_router)
router.include_router(review_router)
