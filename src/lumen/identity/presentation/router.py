from fastapi import APIRouter

from lumen.identity.presentation.v1.auth import router as auth_router
from lumen.identity.presentation.v1.integrations import router as integrations_router
from lumen.identity.presentation.v1.users import router as users_router

router = APIRouter()
router.include_router(auth_router)
router.include_router(integrations_router)
router.include_router(users_router)
