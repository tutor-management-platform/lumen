from datetime import date
from typing import Any

from sqlalchemy import ColumnElement, Date, delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.db.mapper import BaseMapper
from lumen.core.errors import ResourceNotFoundError
from lumen.finance.domain.balance import MonthTotal, PaymentTotal
from lumen.finance.domain.payment import Payment, PaymentFilter, PaymentMethod
from lumen.finance.domain.ports import PaymentRepository
from lumen.finance.infrastructure.models import PaymentModel
from lumen.shared.domain.ids import PaymentId, UserId
from lumen.shared.domain.value_objects import Money


class PaymentMapper(BaseMapper[Payment, PaymentModel]):
    def __init__(self) -> None:
        super().__init__(Payment, PaymentModel)

    def to_domain(self, model: PaymentModel) -> Payment:
        return Payment(
            id=model.id,
            tutor_id=model.tutor_id,
            tutor_student_id=model.tutor_student_id,
            amount=Money(amount=model.amount, currency=model.currency),
            method=PaymentMethod(model.method),
            paid_on=model.paid_on,
            note=model.note,
            created_at=model.created_at,
        )

    def to_dict(self, entity: Payment) -> dict[str, Any]:
        return super().to_dict(entity) | {
            "amount": entity.amount.amount,
            "currency": entity.amount.currency,
            "method": entity.method.value,
        }


payment_mapper = PaymentMapper()


def _filters(tutor_id: UserId, payment_filter: PaymentFilter) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = [PaymentModel.tutor_id == tutor_id]
    if payment_filter.tutor_student_id is not None:
        filters.append(PaymentModel.tutor_student_id == payment_filter.tutor_student_id)
    if payment_filter.start is not None:
        filters.append(PaymentModel.paid_on >= payment_filter.start)
    if payment_filter.end is not None:
        filters.append(PaymentModel.paid_on <= payment_filter.end)
    if payment_filter.method is not None:
        filters.append(PaymentModel.method == payment_filter.method.value)
    return filters


class SqlAlchemyPaymentRepository(PaymentRepository):
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, payment: Payment) -> None:
        await self.session.execute(insert(PaymentModel).values(**payment_mapper.to_dict(payment)))

    async def get_for_tutor(self, tutor_id: UserId, payment_id: PaymentId) -> Payment:
        model = await self.session.scalar(
            select(PaymentModel).where(
                PaymentModel.id == payment_id, PaymentModel.tutor_id == tutor_id
            )
        )
        if model is None:
            raise ResourceNotFoundError("Payment", payment_id)
        return payment_mapper.to_domain(model)

    async def delete(self, payment_id: PaymentId) -> None:
        await self.session.execute(delete(PaymentModel).where(PaymentModel.id == payment_id))

    async def list_by_tutor(
        self, tutor_id: UserId, payment_filter: PaymentFilter, limit: int, offset: int
    ) -> list[Payment]:
        models = (
            (
                await self.session.execute(
                    select(PaymentModel)
                    .where(*_filters(tutor_id, payment_filter))
                    .order_by(PaymentModel.paid_on.desc(), PaymentModel.created_at.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            .scalars()
            .all()
        )
        return [payment_mapper.to_domain(model) for model in models]

    async def count_by_tutor(self, tutor_id: UserId, payment_filter: PaymentFilter) -> int:
        return (
            await self.session.execute(
                select(func.count())
                .select_from(PaymentModel)
                .where(*_filters(tutor_id, payment_filter))
            )
        ).scalar_one()

    async def totals_by_student(self, tutor_id: UserId) -> list[PaymentTotal]:
        rows = await self.session.execute(
            select(
                PaymentModel.tutor_student_id,
                PaymentModel.currency,
                func.sum(PaymentModel.amount),
                func.max(PaymentModel.paid_on),
            )
            .where(PaymentModel.tutor_id == tutor_id)
            .group_by(PaymentModel.tutor_student_id, PaymentModel.currency)
        )
        return [
            PaymentTotal(
                tutor_student_id=tutor_student_id,
                currency=currency,
                paid=paid,
                last_paid_on=last_paid_on,
            )
            for tutor_student_id, currency, paid, last_paid_on in rows.all()
        ]

    async def totals_by_month(self, tutor_id: UserId, since: date) -> list[MonthTotal]:
        month = func.date_trunc("month", PaymentModel.paid_on).cast(Date)
        rows = await self.session.execute(
            select(month, PaymentModel.currency, func.sum(PaymentModel.amount))
            .where(PaymentModel.tutor_id == tutor_id, PaymentModel.paid_on >= since)
            .group_by(month, PaymentModel.currency)
        )
        return [
            MonthTotal(month=month, currency=currency, amount=amount)
            for month, currency, amount in rows.all()
        ]
