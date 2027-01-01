from typing import Annotated

from fastapi import Depends

from lumen.core.deps import SessionDep, UowDep
from lumen.finance.application.balances import (
    GetBalancesUseCase,
    GetMoneySummaryUseCase,
    GetMonthlyFiguresUseCase,
)
from lumen.finance.application.payments import (
    DeletePaymentUseCase,
    GetPaymentsUseCase,
    RecordPaymentUseCase,
)
from lumen.finance.domain.balance import BalanceCalculator
from lumen.finance.domain.ports import PaymentRepository
from lumen.finance.infrastructure.repositories import SqlAlchemyPaymentRepository
from lumen.identity.presentation import GetCurrentUserUseCaseDep
from lumen.scheduling.presentation import GetBillableLessonsUseCaseDep
from lumen.student.presentation import GetStudentDetailUseCaseDep
from lumen.workspace.presentation import GetMembershipHistoryUseCaseDep


def get_payment_repository(session: SessionDep) -> PaymentRepository:
    return SqlAlchemyPaymentRepository(session)


PaymentRepositoryDep = Annotated[PaymentRepository, Depends(get_payment_repository)]


def get_record_payment_use_case(
    uow: UowDep,
    payment_repo: PaymentRepositoryDep,
    get_student: GetStudentDetailUseCaseDep,
    get_user: GetCurrentUserUseCaseDep,
) -> RecordPaymentUseCase:
    return RecordPaymentUseCase(uow, payment_repo, get_student, get_user)


RecordPaymentUseCaseDep = Annotated[RecordPaymentUseCase, Depends(get_record_payment_use_case)]


def get_payments_use_case(payment_repo: PaymentRepositoryDep) -> GetPaymentsUseCase:
    return GetPaymentsUseCase(payment_repo)


GetPaymentsUseCaseDep = Annotated[GetPaymentsUseCase, Depends(get_payments_use_case)]


def get_delete_payment_use_case(
    uow: UowDep, payment_repo: PaymentRepositoryDep
) -> DeletePaymentUseCase:
    return DeletePaymentUseCase(uow, payment_repo)


DeletePaymentUseCaseDep = Annotated[DeletePaymentUseCase, Depends(get_delete_payment_use_case)]


def get_balances_use_case(
    payment_repo: PaymentRepositoryDep,
    get_billable_lessons: GetBillableLessonsUseCaseDep,
    get_membership_history: GetMembershipHistoryUseCaseDep,
    get_user: GetCurrentUserUseCaseDep,
) -> GetBalancesUseCase:
    return GetBalancesUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


GetBalancesUseCaseDep = Annotated[GetBalancesUseCase, Depends(get_balances_use_case)]


def get_monthly_figures_use_case(
    payment_repo: PaymentRepositoryDep,
    get_billable_lessons: GetBillableLessonsUseCaseDep,
    get_membership_history: GetMembershipHistoryUseCaseDep,
    get_user: GetCurrentUserUseCaseDep,
) -> GetMonthlyFiguresUseCase:
    return GetMonthlyFiguresUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


GetMonthlyFiguresUseCaseDep = Annotated[
    GetMonthlyFiguresUseCase, Depends(get_monthly_figures_use_case)
]


def get_money_summary_use_case(
    payment_repo: PaymentRepositoryDep,
    get_billable_lessons: GetBillableLessonsUseCaseDep,
    get_membership_history: GetMembershipHistoryUseCaseDep,
    get_user: GetCurrentUserUseCaseDep,
) -> GetMoneySummaryUseCase:
    return GetMoneySummaryUseCase(
        payment_repo, get_billable_lessons, get_membership_history, get_user, BalanceCalculator()
    )


GetMoneySummaryUseCaseDep = Annotated[GetMoneySummaryUseCase, Depends(get_money_summary_use_case)]
