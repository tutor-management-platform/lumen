from fastapi import APIRouter

from lumen.identity.presentation.api.endpoints import auth, oauth, user

router = APIRouter()
router.include_router(auth.router)
router.include_router(user.router)

oauth_router = APIRouter()
oauth_router.include_router(oauth.router)
