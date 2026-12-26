from datetime import date, timedelta
from decimal import Decimal

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.finance.domain.balance import MonthTotal, PaymentTotal
from lumen.finance.domain.payment import PaymentFilter, PaymentMethod
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest

EVERYTHING = PaymentFilter()
FIRST_PAGE = PageRequest(page=0, size=10)


class TestCreate:
    # GIVEN a payment with every field filled in
    # WHEN it is stored and read back
    # THEN the stored payment has the same values
    async def test_round_trips_every_field(self, payments, make_payment, tutor_id):
        payment = make_payment(
            amount=Money(amount=Decimal("123.45"), currency="EUR"),
            method=PaymentMethod.CARD,
            note="for November",
        )

        await payments.create(payment)

        stored = await payments.get_for_tutor(tutor_id, payment.id)
        assert stored.model_dump() == payment.model_dump()

    # GIVEN a stored payment
    # WHEN its method is set to a value that the app does not know
    # THEN the database refuses the change
    async def test_rejects_an_unknown_method(self, payments, payment, session):
        await payments.create(payment)

        with pytest.raises(IntegrityError):
            await session.execute(
                sa.text("UPDATE payment SET method = 'BLIK' WHERE id = :id"), {"id": payment.id}
            )


class TestGetForTutor:
    # GIVEN two stored payments of the tutor
    # WHEN one of them is read by id
    # THEN this payment is returned
    async def test_finds_the_requested_payment(self, payments, make_payment, tutor_id):
        requested, other = make_payment(), make_payment()
        for payment in (other, requested):
            await payments.create(payment)

        assert await payments.get_for_tutor(tutor_id, requested.id) == requested

    # GIVEN a payment of the tutor, first not stored and then stored
    # WHEN another tutor reads it by id
    # THEN both answers are the same "not found" error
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
    # GIVEN two stored payments
    # WHEN one of them is deleted
    # THEN only the other one is left
    async def test_removes_only_that_payment(self, payments, make_payment, tutor_id):
        kept, removed = make_payment(), make_payment()
        await payments.create(kept)
        await payments.create(removed)

        await payments.delete(removed.id)

        page = await payments.list_for_tutor(tutor_id, EVERYTHING, FIRST_PAGE)
        assert page == Page(items=[kept], total=1)


class TestListForTutor:
    # GIVEN payments with different dates, two of them on the same day
    # WHEN the payments are listed
    # THEN the newest date comes first, and on the same day the one recorded last
    async def test_lists_the_newest_payment_first(self, payments, make_payment, tutor_id):
        now = utcnow()
        recorded_last = make_payment(created_at=now)
        recorded_first = make_payment(created_at=now - timedelta(hours=1))
        paid_earlier = make_payment(paid_on=date(2026, 11, 1), created_at=now)
        for payment in (recorded_first, paid_earlier, recorded_last):
            await payments.create(payment)

        page = await payments.list_for_tutor(tutor_id, EVERYTHING, FIRST_PAGE)

        assert page == Page(items=[recorded_last, recorded_first, paid_earlier], total=3)

    # GIVEN a payment of the tutor and a payment of another tutor
    # WHEN the tutor lists the payments
    # THEN only the own payment is returned
    async def test_leaves_out_the_payments_of_another_tutor(
        self, payments, payment, make_payment, tutor_id, other_tutor_id, stored_roster_entries
    ):
        foreign = make_payment(
            tutor_id=other_tutor_id,
            tutor_student_id=await stored_roster_entries("mia@lumen.io", other_tutor_id),
        )
        for stored in (payment, foreign):
            await payments.create(stored)

        page = await payments.list_for_tutor(tutor_id, EVERYTHING, FIRST_PAGE)

        assert page == Page(items=[payment], total=1)

    # GIVEN payments that differ in the student, the date or the method
    # WHEN the list is filtered by all three
    # THEN only the payment that matches all of them is returned
    async def test_filters_by_student_range_and_method(
        self, payments, make_payment, tutor_id, stored_roster_entries
    ):
        other_entry = await stored_roster_entries("mia@lumen.io")
        day = date(2026, 11, 10)
        match = make_payment(paid_on=day, method=PaymentMethod.CARD)
        for payment in (
            match,
            make_payment(paid_on=date(2026, 10, 31), method=PaymentMethod.CARD),
            make_payment(paid_on=date(2026, 11, 11), method=PaymentMethod.CARD),
            make_payment(paid_on=day, method=PaymentMethod.CASH),
            make_payment(paid_on=day, method=PaymentMethod.CARD, tutor_student_id=other_entry),
        ):
            await payments.create(payment)
        payment_filter = PaymentFilter(
            tutor_student_id=match.tutor_student_id,
            start=date(2026, 11, 1),
            end=day,
            method=PaymentMethod.CARD,
        )

        page = await payments.list_for_tutor(tutor_id, payment_filter, FIRST_PAGE)

        assert page == Page(items=[match], total=1)

    # GIVEN five payments recorded at the same moment
    # WHEN they are read in pages of two
    # THEN every payment comes exactly once, and each page has the total of five
    async def test_pages_through_payments_recorded_at_the_same_moment(
        self, payments, make_payment, tutor_id
    ):
        now = utcnow()
        stored = [make_payment(created_at=now) for _ in range(5)]
        for payment in stored[::2] + stored[1::2]:
            await payments.create(payment)

        pages = [
            await payments.list_for_tutor(tutor_id, EVERYTHING, PageRequest(page=number, size=2))
            for number in range(3)
        ]

        assert [item.id for page in pages for item in page.items] == sorted(
            (payment.id for payment in stored), reverse=True
        )
        assert [page.total for page in pages] == [5, 5, 5]


class TestTotalsByStudent:
    # GIVEN payments of two students in two currencies
    # WHEN the totals by student are read
    # THEN there is one total for each student and currency with the last date of payment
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

    # GIVEN a tutor without payments
    # WHEN the totals by student are read
    # THEN the result is empty
    async def test_answers_nothing_for_a_tutor_without_payments(self, payments, tutor_id):
        assert await payments.totals_by_student(tutor_id) == []


class TestTotalsByMonth:
    # GIVEN payments in three months and two currencies
    # WHEN the totals by month are read from October
    # THEN September is left out, and each month and currency has its own total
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

    # GIVEN a payment of the tutor
    # WHEN another tutor reads the totals by month
    # THEN the result is empty
    async def test_skips_the_payments_of_another_tutor(self, payments, payment, other_tutor_id):
        await payments.create(payment)

        assert await payments.totals_by_month(other_tutor_id, date(2026, 1, 1)) == []


class TestCascade:
    # GIVEN a stored payment of a student
    # WHEN the student is removed from the students of the tutor in the database
    # THEN the payment is removed too
    async def test_drops_the_payments_with_the_roster_entry(
        self, payments, payment, session, tutor_id
    ):
        await payments.create(payment)

        await session.execute(
            sa.text("DELETE FROM tutor_student WHERE id = :id"), {"id": payment.tutor_student_id}
        )

        page = await payments.list_for_tutor(tutor_id, EVERYTHING, FIRST_PAGE)
        assert page == Page(items=[], total=0)
