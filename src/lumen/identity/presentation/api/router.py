from fastapi import APIRouter

from lumen.identity.presentation.api.v1 import auth, integrations, user

router = APIRouter()
router.include_router(auth.router)
router.include_router(integrations.router)
router.include_router(user.router)
