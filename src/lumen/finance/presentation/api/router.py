from fastapi import APIRouter

from lumen.finance.presentation.api.endpoints import balance, payment

router = APIRouter()
router.include_router(balance.router)
router.include_router(payment.router)
