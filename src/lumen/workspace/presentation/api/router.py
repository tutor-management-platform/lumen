from fastapi import APIRouter

from lumen.workspace.presentation.api.endpoints import (
    homework,
    homework_attachment,
    homework_review,
    homework_submission,
    workspace,
)

router = APIRouter()
router.include_router(workspace.router)
router.include_router(homework.router)
router.include_router(homework_attachment.router)
router.include_router(homework_submission.router)
router.include_router(homework_review.router)
