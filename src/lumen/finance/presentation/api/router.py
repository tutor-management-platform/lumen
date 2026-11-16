from fastapi import APIRouter

from lumen.finance.presentation.api.endpoints import payment

router = APIRouter()
router.include_router(payment.router)
