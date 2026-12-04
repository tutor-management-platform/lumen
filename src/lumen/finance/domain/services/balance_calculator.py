from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from lumen.finance.domain.value_objects import (
    Balance,
    Charge,
    ChargeableLesson,
    MembershipPeriod,
    MonthlyFigure,
    MonthTotal,
    PaymentTotal,
)
from lumen.shared.domain.ids import TutorStudentId, WorkspaceId


class BalanceCalculator:
    def charges(
        self, lessons: Iterable[ChargeableLesson], memberships: Iterable[MembershipPeriod]
    ) -> list[Charge]:
        periods: dict[WorkspaceId, list[MembershipPeriod]] = defaultdict(list)
        for period in memberships:
            periods[period.workspace_id].append(period)

        return [
            Charge(
                lesson_id=lesson.lesson_id,
                tutor_student_id=period.tutor_student_id,
                amount=lesson.price,
                charged_at=lesson.scheduled_start,
            )
            for lesson in lessons
            for period in periods[lesson.workspace_id]
            if self._covers(period, lesson.scheduled_start)
            and period.tutor_student_id not in lesson.excused
        ]

    def balances(
        self, charges: Iterable[Charge], payments: Iterable[PaymentTotal], timezone: ZoneInfo
    ) -> list[Balance]:
        rows: dict[tuple[TutorStudentId, str], Balance] = {}

        for charge in charges:
            key = (charge.tutor_student_id, charge.amount.currency)
            row = rows.get(key) or Balance(tutor_student_id=key[0], currency=key[1])
            charged_on = charge.charged_at.astimezone(timezone).date()
            rows[key] = row.model_copy(
                update={
                    "charged": row.charged + charge.amount.amount,
                    "last_charged_on": max(row.last_charged_on or charged_on, charged_on),
                }
            )

        for payment in payments:
            key = (payment.tutor_student_id, payment.currency)
            row = rows.get(key) or Balance(tutor_student_id=key[0], currency=key[1])
            rows[key] = row.model_copy(
                update={"paid": payment.paid, "last_paid_on": payment.last_paid_on}
            )

        return sorted(
            rows.values(), key=lambda row: (row.balance, str(row.tutor_student_id), row.currency)
        )

    def month_window(self, now: datetime, count: int, timezone: ZoneInfo) -> list[date]:
        current = now.astimezone(timezone).date().replace(day=1)
        return [self._shift(current, offset) for offset in range(1 - count, 1)]

    def monthly(
        self,
        charges: Iterable[Charge],
        received: Iterable[MonthTotal],
        months: Sequence[date],
        timezone: ZoneInfo,
    ) -> list[MonthlyFigure]:
        earned: dict[tuple[date, str], Decimal] = defaultdict(Decimal)
        for charge in charges:
            month = charge.charged_at.astimezone(timezone).date().replace(day=1)
            earned[(month, charge.amount.currency)] += charge.amount.amount
        paid = {(total.month, total.currency): total.amount for total in received}

        currencies: set[str] = set()
        for month, currency in earned | paid:
            if month in months:
                currencies.add(currency)

        figures: list[MonthlyFigure] = []
        for month in months:
            for currency in sorted(currencies):
                figures.append(
                    MonthlyFigure(
                        month=month,
                        currency=currency,
                        earned=earned.get((month, currency), Decimal(0)),
                        received=paid.get((month, currency), Decimal(0)),
                    )
                )
        return figures

    @staticmethod
    def _shift(month: date, offset: int) -> date:
        index = month.year * 12 + month.month - 1 + offset
        return date(index // 12, index % 12 + 1, 1)

    @staticmethod
    def _covers(period: MembershipPeriod, moment: datetime) -> bool:
        return period.added_at <= moment and (
            period.removed_at is None or period.removed_at > moment
        )
