from lumen.core.usecase import UseCase
from lumen.finance.domain.interfaces.repositories import PaymentRepository
from lumen.finance.domain.services import BalanceCalculator
from lumen.finance.domain.value_objects import MonthlyFigure
from lumen.identity.domain.entities import User
from lumen.scheduling.application.dto import BillableLesson
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities import WorkspaceMembership


class GetMonthlyFiguresUseCase:
    def __init__(
        self,
        payment_repo: PaymentRepository,
        get_billable_lessons: UseCase[[UserId], list[BillableLesson]],
        get_membership_history: UseCase[[UserId], list[WorkspaceMembership]],
        get_user: UseCase[[UserId], User],
        calculator: BalanceCalculator,
    ) -> None:
        self.payment_repo = payment_repo
        self.get_billable_lessons = get_billable_lessons
        self.get_membership_history = get_membership_history
        self.get_user = get_user
        self.calculator = calculator

    async def __call__(self, tutor_id: UserId, months: int) -> list[MonthlyFigure]:
        tutor = await self.get_user(tutor_id)
        window = self.calculator.month_window(utcnow(), months, tutor.timezone)
        charges = self.calculator.charges(
            await self.get_billable_lessons(tutor_id),
            await self.get_membership_history(tutor_id),
        )
        received = await self.payment_repo.totals_by_month(tutor_id, window[0])
        return self.calculator.monthly(charges, received, window, tutor.timezone)
