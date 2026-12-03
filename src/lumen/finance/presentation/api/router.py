from fastapi import APIRouter

from lumen.finance.presentation.api.endpoints import balance, monthly, payment

router = APIRouter()
router.include_router(balance.router)
router.include_router(monthly.router)
router.include_router(payment.router)
