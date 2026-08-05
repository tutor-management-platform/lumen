from fastapi import APIRouter

from lumen.student.presentation.api.endpoints import student

router = APIRouter()
router.include_router(student.router)
