from fastapi import APIRouter

from lumen.identity.presentation.api.endpoints import auth, user

router = APIRouter()
router.include_router(auth.router)
router.include_router(user.router)
