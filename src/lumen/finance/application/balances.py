from dataclasses import dataclass

from pydantic import BaseModel

from lumen.finance.domain.balance import Balance, BalanceCalculator, MonthlyFigure
from lumen.finance.domain.ports import PaymentRepository
from lumen.identity.application.users import GetCurrentUserUseCase
from lumen.scheduling.application.billing import GetBillableLessonsUseCase
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.application.members import GetMembershipHistoryUseCase


@dataclass(frozen=True, slots=True)
class GetBalancesUseCase:
    payment_repo: PaymentRepository
    get_billable_lessons: GetBillableLessonsUseCase
    get_membership_history: GetMembershipHistoryUseCase
    get_user: GetCurrentUserUseCase
    calculator: BalanceCalculator

    async def __call__(
        self, tutor_id: UserId, tutor_student_id: TutorStudentId | None = None
    ) -> list[Balance]:
        tutor = await self.get_user(tutor_id)
        charges = self.calculator.charges(
            await self.get_billable_lessons(tutor_id),
            await self.get_membership_history(tutor_id),
        )
        rows = self.calculator.balances(
            charges, await self.payment_repo.totals_by_student(tutor_id), tutor.timezone
        )
        if tutor_student_id is None:
            return rows
        return [row for row in rows if row.tutor_student_id == tutor_student_id]


@dataclass(frozen=True, slots=True)
class GetMonthlyFiguresUseCase:
    payment_repo: PaymentRepository
    get_billable_lessons: GetBillableLessonsUseCase
    get_membership_history: GetMembershipHistoryUseCase
    get_user: GetCurrentUserUseCase
    calculator: BalanceCalculator

    async def __call__(self, tutor_id: UserId, months: int) -> list[MonthlyFigure]:
        tutor = await self.get_user(tutor_id)
        window = self.calculator.month_window(utcnow(), months, tutor.timezone)
        charges = self.calculator.charges(
            await self.get_billable_lessons(tutor_id),
            await self.get_membership_history(tutor_id),
        )
        received = await self.payment_repo.totals_by_month(tutor_id, window[0])
        return self.calculator.monthly(charges, received, window, tutor.timezone)


class MoneySummary(BaseModel):
    balances: list[Balance]
    month: list[MonthlyFigure]


@dataclass(frozen=True, slots=True)
class GetMoneySummaryUseCase:
    payment_repo: PaymentRepository
    get_billable_lessons: GetBillableLessonsUseCase
    get_membership_history: GetMembershipHistoryUseCase
    get_user: GetCurrentUserUseCase
    calculator: BalanceCalculator

    async def __call__(self, tutor_id: UserId) -> MoneySummary:
        timezone = (await self.get_user(tutor_id)).timezone
        window = self.calculator.month_window(utcnow(), 1, timezone)
        charges = self.calculator.charges(
            await self.get_billable_lessons(tutor_id),
            await self.get_membership_history(tutor_id),
        )
        paid = await self.payment_repo.totals_by_student(tutor_id)
        received = await self.payment_repo.totals_by_month(tutor_id, window[0])
        return MoneySummary(
            balances=self.calculator.balances(charges, paid, timezone),
            month=self.calculator.monthly(charges, received, window, timezone),
        )
