from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from lumen.shared.domain.mixins import utcnow

WARSAW = ZoneInfo("Europe/Warsaw")


class TestGetMonthlyFigures:
    async def test_sets_the_received_against_the_earned_month_by_month(
        self, client, payload, charged_lessons
    ):
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post("/api/payments", json=payload | {"amount": "100.00", "paidOn": paid_on})

        body = (await client.get("/api/finance/monthly")).json()

        assert len(body) == 12
        assert {row["currency"] for row in body} == {"PLN"}
        assert [row["month"] for row in body] == sorted(row["month"] for row in body)
        assert sum(Decimal(row["earned"]) for row in body) == Decimal("180.00")
        assert sum(Decimal(row["received"]) for row in body) == Decimal("100.00")

    async def test_ends_with_the_current_month(self, client, payload):
        today = utcnow().astimezone(WARSAW).date()
        await client.post("/api/payments", json=payload | {"paidOn": today.isoformat()})

        body = (await client.get("/api/finance/monthly", params={"months": 3})).json()

        assert len(body) == 3
        assert body[-1]["month"] == today.replace(day=1).isoformat()

    async def test_answers_nothing_without_money(self, client, signed_in):
        assert (await client.get("/api/finance/monthly")).json() == []

    @pytest.mark.parametrize("months", [0, 25])
    async def test_rejects_an_unusable_number_of_months(self, client, signed_in, months):
        response = await client.get("/api/finance/monthly", params={"months": months})

        assert response.status_code == 400

    async def test_hides_the_figures_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/payments", json=payload)
        await client.post("/api/auth/login", json=other_tutor)

        assert (await client.get("/api/finance/monthly")).json() == []

    async def test_is_tutor_only(self, client, roster_entry, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get("/api/finance/monthly")

        assert response.status_code == 403
