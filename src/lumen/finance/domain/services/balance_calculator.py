from collections import defaultdict
from collections.abc import Iterable
from datetime import datetime
from zoneinfo import ZoneInfo

from lumen.finance.domain.value_objects import (
    Balance,
    Charge,
    ChargeableLesson,
    MembershipPeriod,
    PaymentTotal,
)
from lumen.shared.domain.ids import TutorStudentId, WorkspaceId


class BalanceCalculator:
    def __init__(self, timezone: ZoneInfo) -> None:
        self.timezone = timezone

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
        self, charges: Iterable[Charge], payments: Iterable[PaymentTotal]
    ) -> list[Balance]:
        rows: dict[tuple[TutorStudentId, str], Balance] = {}

        for charge in charges:
            key = (charge.tutor_student_id, charge.amount.currency)
            row = rows.get(key) or Balance(tutor_student_id=key[0], currency=key[1])
            charged_on = charge.charged_at.astimezone(self.timezone).date()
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

    @staticmethod
    def _covers(period: MembershipPeriod, moment: datetime) -> bool:
        return period.added_at <= moment and (
            period.removed_at is None or period.removed_at > moment
        )
