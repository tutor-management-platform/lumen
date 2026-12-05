from fastapi import APIRouter

from lumen.student.presentation.api.endpoints import invitation, student

router = APIRouter()
router.include_router(invitation.tutor_router)
router.include_router(invitation.public_router)
router.include_router(student.router)
