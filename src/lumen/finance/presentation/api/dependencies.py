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
    GetBalancesUseCase,
    GetMonthlyFiguresUseCase,
    GetPaymentsUseCase,
    RecordPaymentUseCase,
)
from lumen.finance.domain.entities import Payment
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.finance.domain.services import BalanceCalculator
from lumen.finance.domain.value_objects import Balance, MonthlyFigure, PaymentFilter
from lumen.finance.infrastructure.db.repositories import SqlAlchemyPaymentRepository
from lumen.identity.presentation.api import CurrentUserUseCaseDep, UserRepositoryDep
from lumen.scheduling.presentation.api import BillableLessonsUseCaseDep
from lumen.shared.domain.ids import PaymentId, TutorStudentId, UserId
from lumen.student.presentation.api import StudentDetailUseCaseDep
from lumen.workspace.presentation.api import MembershipHistoryUseCaseDep

UowDep = Annotated[UnitOfWork, Depends(get_uow)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_payment_repository(session: SessionDep) -> PaymentRepository:
    return SqlAlchemyPaymentRepository(session)


PaymentRepositoryDep = Annotated[PaymentRepository, Depends(get_payment_repository)]


def get_record_payment_use_case(
    uow: UowDep,
    payment_repo: PaymentRepositoryDep,
    get_student: StudentDetailUseCaseDep,
    user_repo: UserRepositoryDep,
) -> RecordPaymentUseCase:
    return RecordPaymentUseCase(uow, payment_repo, get_student, user_repo)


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


def get_balances_use_case(
    payment_repo: PaymentRepositoryDep,
    get_billable_lessons: BillableLessonsUseCaseDep,
    get_membership_history: MembershipHistoryUseCaseDep,
    get_user: CurrentUserUseCaseDep,
) -> GetBalancesUseCase:
    return GetBalancesUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


GetBalancesUseCaseDep = Annotated[
    UseCase[[UserId, TutorStudentId | None], list[Balance]],
    Depends(get_balances_use_case),
]


def get_monthly_figures_use_case(
    payment_repo: PaymentRepositoryDep,
    get_billable_lessons: BillableLessonsUseCaseDep,
    get_membership_history: MembershipHistoryUseCaseDep,
    get_user: CurrentUserUseCaseDep,
) -> GetMonthlyFiguresUseCase:
    return GetMonthlyFiguresUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


GetMonthlyFiguresUseCaseDep = Annotated[
    UseCase[[UserId, int], list[MonthlyFigure]],
    Depends(get_monthly_figures_use_case),
]
