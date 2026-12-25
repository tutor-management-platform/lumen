from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.session import get_session, get_uow
from lumen.core.db.uow import UnitOfWork
from lumen.core.schemas.pagination import PageResponse
from lumen.core.usecase import UseCase
from lumen.finance.application.balances import GetBalancesUseCase, GetMonthlyFiguresUseCase
from lumen.finance.application.payments import (
    DeletePaymentUseCase,
    GetPaymentsUseCase,
    RecordPaymentCommand,
    RecordPaymentUseCase,
)
from lumen.finance.domain.balance import Balance, BalanceCalculator, MonthlyFigure
from lumen.finance.domain.payment import Payment, PaymentFilter
from lumen.finance.domain.ports import PaymentRepository
from lumen.finance.infrastructure.repositories import SqlAlchemyPaymentRepository
from lumen.identity.presentation import CurrentUserUseCaseDep
from lumen.scheduling.presentation import BillableLessonsUseCaseDep
from lumen.shared.domain.ids import PaymentId, TutorStudentId, UserId
from lumen.shared.pagination import PageRequest
from lumen.student.presentation import StudentDetailUseCaseDep
from lumen.workspace.presentation import MembershipHistoryUseCaseDep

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
