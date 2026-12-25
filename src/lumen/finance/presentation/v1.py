from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.finance.domain.payment import PaymentFilter, PaymentMethod
from lumen.finance.presentation.dependencies import (
    DeletePaymentUseCaseDep,
    GetBalancesUseCaseDep,
    GetMonthlyFiguresUseCaseDep,
    GetPaymentsUseCaseDep,
    RecordPaymentUseCaseDep,
)
from lumen.finance.presentation.schemas import (
    BalanceResponse,
    MonthlyFigureResponse,
    PaymentResponse,
    RecordPaymentRequest,
)
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import PaymentId, TutorStudentId

balances_router = APIRouter(prefix="/balances", tags=["balances"])


@balances_router.get("")
async def get_balances(
    tutor_id: CurrentTutorId,
    use_case: GetBalancesUseCaseDep,
    tutor_student_id: Annotated[TutorStudentId | None, Query(alias="tutorStudentId")] = None,
) -> list[BalanceResponse]:
    return [BalanceResponse.of(row) for row in await use_case(tutor_id, tutor_student_id)]


monthly_router = APIRouter(prefix="/finance", tags=["finance"])


@monthly_router.get("/monthly")
async def get_monthly_figures(
    tutor_id: CurrentTutorId,
    use_case: GetMonthlyFiguresUseCaseDep,
    months: Annotated[int, Query(ge=1, le=24)] = 12,
) -> list[MonthlyFigureResponse]:
    return [MonthlyFigureResponse.of(figure) for figure in await use_case(tutor_id, months)]


payments_router = APIRouter(prefix="/payments", tags=["payments"])


@payments_router.post("", status_code=status.HTTP_201_CREATED)
async def record_payment(
    request: RecordPaymentRequest,
    tutor_id: CurrentTutorId,
    use_case: RecordPaymentUseCaseDep,
) -> PaymentResponse:
    return PaymentResponse.of(await use_case(tutor_id, request.to_command()))


@payments_router.get("")
async def get_payments(
    tutor_id: CurrentTutorId,
    page_request: PageRequestDep,
    use_case: GetPaymentsUseCaseDep,
    tutor_student_id: Annotated[TutorStudentId | None, Query(alias="tutorStudentId")] = None,
    start: Annotated[date | None, Query(alias="from")] = None,
    end: Annotated[date | None, Query(alias="to")] = None,
    method: PaymentMethod | None = None,
) -> PageResponse[PaymentResponse]:
    payment_filter = PaymentFilter(
        tutor_student_id=tutor_student_id, start=start, end=end, method=method
    )
    page = await use_case(tutor_id, payment_filter, page_request)
    return PageResponse.of(
        [PaymentResponse.of(item) for item in page.content], page_request, page.total_elements
    )


@payments_router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(
    payment_id: PaymentId,
    tutor_id: CurrentTutorId,
    use_case: DeletePaymentUseCaseDep,
) -> None:
    await use_case(tutor_id, payment_id)


router = APIRouter()
router.include_router(balances_router)
router.include_router(monthly_router)
router.include_router(payments_router)
