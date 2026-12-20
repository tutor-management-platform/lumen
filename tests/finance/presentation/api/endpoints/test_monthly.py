from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from lumen.shared.domain.mixins import utcnow

WARSAW = ZoneInfo("Europe/Warsaw")


class TestGetMonthlyFigures:
    async def test_sets_the_received_against_the_earned_month_by_month(
        self, client, payload, charged_lessons
    ):
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post("/api/payments", json=payload | {"amount": "100.00", "paidOn": paid_on})
        current_month = utcnow().astimezone(WARSAW).date().replace(day=1).isoformat()

        year = (await client.get("/api/finance/monthly")).json()
        quarter = (await client.get("/api/finance/monthly", params={"months": 3})).json()

        assert len(year) == 12
        assert {row["currency"] for row in year} == {"PLN"}
        assert [row["month"] for row in year] == sorted(row["month"] for row in year)
        assert sum(Decimal(row["earned"]) for row in year) == Decimal("180.00")
        assert sum(Decimal(row["received"]) for row in year) == Decimal("100.00")
        assert (len(quarter), quarter[-1]["month"]) == (3, current_month)

    async def test_answers_nothing_without_money(self, client, signed_in):
        assert (await client.get("/api/finance/monthly")).json() == []

    async def test_rejects_an_unusable_number_of_months(self, client, signed_in):
        codes = [
            (await client.get("/api/finance/monthly", params={"months": months})).status_code
            for months in (0, 25)
        ]

        assert codes == [400, 400]

    async def test_hides_the_figures_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/payments", json=payload)
        await client.post("/api/auth/login", json=other_tutor)

        assert (await client.get("/api/finance/monthly")).json() == []

    async def test_is_tutor_only(self, client, roster_entry, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        codes = [
            (await client.get("/api/finance/monthly")).status_code,
            (await client.get("/api/balances")).status_code,
        ]

        assert codes == [403, 403]
