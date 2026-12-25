from collections import defaultdict
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, BaseModel, ConfigDict

from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money


class PaymentTotal(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId
    currency: str
    paid: Decimal
    last_paid_on: date


class Balance(BaseModel):
    model_config = ConfigDict(frozen=True)

    tutor_student_id: TutorStudentId
    currency: str
    charged: Decimal = Decimal(0)
    paid: Decimal = Decimal(0)
    last_charged_on: date | None = None
    last_paid_on: date | None = None

    @property
    def balance(self) -> Decimal:
        return self.paid - self.charged


class MonthTotal(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: date
    currency: str
    amount: Decimal


class MonthlyFigure(BaseModel):
    model_config = ConfigDict(frozen=True)

    month: date
    currency: str
    earned: Decimal = Decimal(0)
    received: Decimal = Decimal(0)


class ChargeableLesson(Protocol):
    @property
    def lesson_id(self) -> LessonId: ...

    @property
    def workspace_id(self) -> WorkspaceId: ...

    @property
    def scheduled_start(self) -> datetime: ...

    @property
    def price(self) -> Money: ...

    @property
    def excused(self) -> frozenset[TutorStudentId]: ...


class MembershipPeriod(Protocol):
    @property
    def workspace_id(self) -> WorkspaceId: ...

    @property
    def tutor_student_id(self) -> TutorStudentId: ...

    @property
    def added_at(self) -> datetime: ...

    @property
    def removed_at(self) -> datetime | None: ...


class Charge(BaseModel):
    model_config = ConfigDict(frozen=True)

    lesson_id: LessonId
    tutor_student_id: TutorStudentId
    amount: Money
    charged_at: AwareDatetime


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
