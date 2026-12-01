from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, status

from lumen.core.deps import PageRequestDep
from lumen.core.schemas.pagination import PageResponse
from lumen.finance.domain.enums import PaymentMethod
from lumen.finance.domain.value_objects import PaymentFilter
from lumen.finance.presentation.api.dependencies import (
    DeletePaymentUseCaseDep,
    GetPaymentsUseCaseDep,
    RecordPaymentUseCaseDep,
)
from lumen.finance.presentation.api.schemas.payment import PaymentResponse, RecordPaymentRequest
from lumen.identity.presentation.api import CurrentTutorId
from lumen.shared.domain.ids import PaymentId, TutorStudentId

router = APIRouter(prefix="/payments", tags=["payments"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def record_payment(
    request: RecordPaymentRequest,
    tutor_id: CurrentTutorId,
    use_case: RecordPaymentUseCaseDep,
) -> PaymentResponse:
    return PaymentResponse.of(await use_case(tutor_id, request.to_command()))


@router.get("")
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


@router.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(
    payment_id: PaymentId,
    tutor_id: CurrentTutorId,
    use_case: DeletePaymentUseCaseDep,
) -> None:
    await use_case(tutor_id, payment_id)
