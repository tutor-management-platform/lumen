from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import InvalidInputError, ResourceNotFoundError
from lumen.core.schemas.pagination import PageResponse
from lumen.core.usecase import UseCase
from lumen.finance.domain.payment import MAX_NOTE_LENGTH, Payment, PaymentFilter, PaymentMethod
from lumen.finance.domain.ports import PaymentRepository
from lumen.identity.domain.user import User
from lumen.shared.domain.ids import PaymentId, TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.pagination import PageRequest
from lumen.student.application.students import StudentEntry


class RecordPaymentCommand(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    tutor_student_id: TutorStudentId
    amount: Money
    method: PaymentMethod
    paid_on: date
    note: str | None = Field(default=None, max_length=MAX_NOTE_LENGTH)


class RecordPaymentUseCase:
    def __init__(
        self,
        uow: UnitOfWork,
        payment_repo: PaymentRepository,
        get_student: UseCase[[UserId, TutorStudentId], StudentEntry],
        get_user: UseCase[[UserId], User],
    ) -> None:
        self.uow = uow
        self.payment_repo = payment_repo
        self.get_student = get_student
        self.get_user = get_user

    async def __call__(self, tutor_id: UserId, command: RecordPaymentCommand) -> Payment:
        await self.get_student(tutor_id, command.tutor_student_id)
        tutor = await self.get_user(tutor_id)
        if command.paid_on > utcnow().astimezone(tutor.timezone).date():
            raise InvalidInputError("Payment date must not be in the future")

        payment = Payment(tutor_id=tutor_id, **command.model_dump())
        await self.payment_repo.create(payment)
        await self.uow.commit()
        return payment


class GetPaymentsUseCase:
    def __init__(self, payment_repo: PaymentRepository) -> None:
        self.payment_repo = payment_repo

    async def __call__(
        self, tutor_id: UserId, payment_filter: PaymentFilter, page_request: PageRequest
    ) -> PageResponse[Payment]:
        start, end = payment_filter.start, payment_filter.end
        if start is not None and end is not None and start > end:
            raise InvalidInputError("Range start must not be after its end")

        total = await self.payment_repo.count_by_tutor(tutor_id, payment_filter)
        payments = await self.payment_repo.list_by_tutor(
            tutor_id, payment_filter, page_request.limit, page_request.offset
        )
        return PageResponse.of(payments, page_request, total)


class DeletePaymentUseCase:
    def __init__(self, uow: UnitOfWork, payment_repo: PaymentRepository) -> None:
        self.uow = uow
        self.payment_repo = payment_repo

    async def __call__(self, tutor_id: UserId, payment_id: PaymentId) -> None:
        payment = await self.payment_repo.get_by_id(payment_id)
        if payment is None or payment.tutor_id != tutor_id:
            raise ResourceNotFoundError("Payment", payment_id)

        await self.payment_repo.delete(payment_id)
        await self.uow.commit()
