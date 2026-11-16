from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageRequest, PageResponse
from lumen.core.usecase import UseCase
from lumen.finance.application.dto import RecordPaymentCommand
from lumen.finance.application.usecases import (
    DeletePaymentUseCase,
    GetPaymentsUseCase,
    RecordPaymentUseCase,
)
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.finance.domain.value_objects import PaymentFilter
from lumen.finance.infrastructure.db.repositories import SqlAlchemyPaymentRepository
from lumen.identity.presentation.api import CurrentUserUseCaseDep
from lumen.shared.domain.ids import PaymentId, UserId
from lumen.student.presentation.api import StudentDetailUseCaseDep

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_payment_repository(session: SessionDep) -> PaymentRepository:
    return SqlAlchemyPaymentRepository(session)


PaymentRepositoryDep = Annotated[PaymentRepository, Depends(get_payment_repository)]


def get_record_payment_use_case(
    uow: UowDep,
    payment_repo: PaymentRepositoryDep,
    get_student: StudentDetailUseCaseDep,
    get_user: CurrentUserUseCaseDep,
) -> RecordPaymentUseCase:
    return RecordPaymentUseCase(uow, payment_repo, get_student, get_user)


RecordPaymentUseCaseDep = Annotated[
    UseCase[[UserId, RecordPaymentCommand], Payment],
    Depends(get_record_payment_use_case),
]


def get_payments_use_case(payment_repo: PaymentRepositoryDep) -> GetPaymentsUseCase:
    return GetPaymentsUseCase(payment_repo)


GetPaymentsUseCaseDep = Annotated[
    UseCase[[UserId, PaymentFilter, PageRequest], PageResponse[Payment]],
    Depends(get_payments_use_case),
]


def get_delete_payment_use_case(
    uow: UowDep, payment_repo: PaymentRepositoryDep
) -> DeletePaymentUseCase:
    return DeletePaymentUseCase(uow, payment_repo)


DeletePaymentUseCaseDep = Annotated[
    UseCase[[UserId, PaymentId], None],
    Depends(get_delete_payment_use_case),
]
