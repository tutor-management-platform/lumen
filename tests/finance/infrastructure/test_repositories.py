from datetime import date
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.core.errors import ResourceNotFoundError
from lumen.finance.domain.balance import MonthTotal, PaymentTotal
from lumen.finance.domain.payment import PaymentFilter, PaymentMethod
from lumen.shared.domain.value_objects import Money

EVERYTHING = PaymentFilter()


class TestCreate:
    async def test_round_trips_every_field(self, payments, make_payment, tutor_id):
        payment = make_payment(
            amount=Money(amount=Decimal("123.45"), currency="EUR"),
            method=PaymentMethod.CARD,
            note="for November",
        )

        await payments.create(payment)

        stored = await payments.get_for_tutor(tutor_id, payment.id)
        assert stored.model_dump() == payment.model_dump()

    async def test_rejects_an_unknown_method(self, payments, payment, session):
        await payments.create(payment)

        with pytest.raises(IntegrityError):
            await session.execute(
                sa.text("UPDATE payment SET method = 'BLIK' WHERE id = :id"), {"id": payment.id}
            )


class TestGetForTutor:
    async def test_finds_the_requested_payment(self, payments, make_payment, tutor_id):
        requested, other = make_payment(), make_payment()
        for payment in (other, requested):
            await payments.create(payment)

        assert await payments.get_for_tutor(tutor_id, requested.id) == requested

    async def test_answers_the_same_for_a_missing_and_a_foreign_payment(
        self, payments, payment, other_tutor_id
    ):
        with pytest.raises(ResourceNotFoundError) as missing:
            await payments.get_for_tutor(other_tutor_id, payment.id)
        await payments.create(payment)
        with pytest.raises(ResourceNotFoundError) as foreign:
            await payments.get_for_tutor(other_tutor_id, payment.id)

        assert str(missing.value) == str(foreign.value) == f"Payment not found: {payment.id}"


class TestDelete:
    async def test_removes_only_that_payment(self, payments, make_payment, tutor_id):
        kept, removed = make_payment(), make_payment()
        await payments.create(kept)
        await payments.create(removed)

        await payments.delete(removed.id)

        assert await payments.list_by_tutor(tutor_id, EVERYTHING, 10, 0) == [kept]


class TestListByTutor:
    async def test_lists_the_newest_payment_first(self, payments, make_payment, tutor_id):
        older = make_payment(paid_on=date(2026, 11, 1))
        newer = make_payment(paid_on=date(2026, 11, 9))
        await payments.create(older)
        await payments.create(newer)

        assert await payments.list_by_tutor(tutor_id, EVERYTHING, 10, 0) == [newer, older]

    async def test_skips_the_payments_of_another_tutor(
        self, payments, make_payment, other_tutor_id, stored_roster_entries
    ):
        foreign = make_payment(
            tutor_id=other_tutor_id,
            tutor_student_id=await stored_roster_entries("mia@lumen.io", other_tutor_id),
        )
        await payments.create(foreign)

        assert await payments.list_by_tutor(foreign.tutor_id, EVERYTHING, 10, 0) == [foreign]
        assert await payments.count_by_tutor(foreign.tutor_id, EVERYTHING) == 1

    async def test_filters_by_student_range_and_method(
        self, payments, make_payment, tutor_id, stored_roster_entries
    ):
        other_entry = await stored_roster_entries("mia@lumen.io")
        match = make_payment(paid_on=date(2026, 11, 10), method=PaymentMethod.CARD)
        for payment in (
            match,
            make_payment(paid_on=date(2026, 10, 31), method=PaymentMethod.CARD),
            make_payment(paid_on=date(2026, 11, 10), method=PaymentMethod.CASH),
            make_payment(tutor_student_id=other_entry, method=PaymentMethod.CARD),
        ):
            await payments.create(payment)
        payment_filter = PaymentFilter(
            tutor_student_id=match.tutor_student_id,
            start=date(2026, 11, 1),
            end=date(2026, 11, 10),
            method=PaymentMethod.CARD,
        )

        assert await payments.list_by_tutor(tutor_id, payment_filter, 10, 0) == [match]
        assert await payments.count_by_tutor(tutor_id, payment_filter) == 1

    async def test_pages_through_the_payments(self, payments, make_payment, tutor_id):
        for day in (1, 2, 3):
            await payments.create(make_payment(paid_on=date(2026, 11, day)))

        page = await payments.list_by_tutor(tutor_id, EVERYTHING, 2, 2)

        assert [payment.paid_on for payment in page] == [date(2026, 11, 1)]
        assert await payments.count_by_tutor(tutor_id, EVERYTHING) == 3


class TestTotalsByStudent:
    async def test_sums_per_student_and_currency(
        self, payments, make_payment, tutor_id, tutor_student_id, stored_roster_entries
    ):
        other_entry = await stored_roster_entries("mia@lumen.io")
        for payment in (
            make_payment(paid_on=date(2026, 11, 1)),
            make_payment(paid_on=date(2026, 11, 7)),
            make_payment(amount=Money(amount=Decimal("20.00"), currency="EUR")),
            make_payment(tutor_student_id=other_entry),
        ):
            await payments.create(payment)

        totals = await payments.totals_by_student(tutor_id)

        assert sorted(totals, key=lambda row: (str(row.tutor_student_id), row.currency)) == sorted(
            [
                PaymentTotal(
                    tutor_student_id=tutor_student_id,
                    currency="PLN",
                    paid=Decimal("180.00"),
                    last_paid_on=date(2026, 11, 7),
                ),
                PaymentTotal(
                    tutor_student_id=tutor_student_id,
                    currency="EUR",
                    paid=Decimal("20.00"),
                    last_paid_on=date(2026, 11, 5),
                ),
                PaymentTotal(
                    tutor_student_id=other_entry,
                    currency="PLN",
                    paid=Decimal("90.00"),
                    last_paid_on=date(2026, 11, 5),
                ),
            ],
            key=lambda row: (str(row.tutor_student_id), row.currency),
        )

    async def test_answers_nothing_for_a_tutor_without_payments(self, payments, tutor_id):
        assert await payments.totals_by_student(tutor_id) == []


class TestTotalsByMonth:
    async def test_sums_per_month_and_currency_since_the_date(
        self, payments, make_payment, tutor_id
    ):
        for payment in (
            make_payment(paid_on=date(2026, 9, 30)),
            make_payment(paid_on=date(2026, 10, 31)),
            make_payment(paid_on=date(2026, 11, 1)),
            make_payment(paid_on=date(2026, 11, 7)),
            make_payment(amount=Money(amount=Decimal("20.00"), currency="EUR")),
        ):
            await payments.create(payment)

        totals = await payments.totals_by_month(tutor_id, date(2026, 10, 1))

        assert sorted(totals, key=lambda row: (row.month, row.currency)) == [
            MonthTotal(month=date(2026, 10, 1), currency="PLN", amount=Decimal("90.00")),
            MonthTotal(month=date(2026, 11, 1), currency="EUR", amount=Decimal("20.00")),
            MonthTotal(month=date(2026, 11, 1), currency="PLN", amount=Decimal("180.00")),
        ]

    async def test_skips_the_payments_of_another_tutor(self, payments, payment, other_tutor_id):
        await payments.create(payment)

        assert await payments.totals_by_month(other_tutor_id, date(2026, 1, 1)) == []


class TestCascade:
    async def test_drops_the_payments_with_the_roster_entry(
        self, payments, payment, session, tutor_id
    ):
        await payments.create(payment)

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": payment.tutor_student_id}
        )

        assert await payments.list_by_tutor(tutor_id, EVERYTHING, 10, 0) == []
