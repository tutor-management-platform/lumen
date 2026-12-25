from datetime import timedelta
from decimal import Decimal
from unittest.mock import ANY
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.shared.domain.mixins import utcnow

WARSAW = ZoneInfo("Europe/Warsaw")


class TestGetBalances:
    async def test_balances_payments_against_charged_lessons_only(
        self, client, payload, roster_entry, schedule, charged_lessons
    ):
        await schedule(40)
        absent, _ = charged_lessons
        await client.put(
            f"/api/lessons/{absent['id']}/attendance/{roster_entry}",
            json={"status": "ABSENT", "chargeable": False, "notified": True},
        )
        cancelled = await schedule(1)
        await client.patch(
            f"/api/lessons/{cancelled['id']}/status",
            json={"status": "CANCELLED", "chargeable": True},
        )
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post("/api/payments", json=payload | {"amount": "100.00", "paidOn": paid_on})

        everyone = (await client.get("/api/balances")).json()
        narrowed = (
            await client.get("/api/balances", params={"tutorStudentId": roster_entry})
        ).json()

        assert everyone == [
            {
                "tutorStudentId": roster_entry,
                "currency": "PLN",
                "charged": "180.00",
                "paid": "100.00",
                "balance": "-80.00",
                "lastChargedOn": everyone[0]["lastChargedOn"],
                "lastPaidOn": paid_on,
            }
        ]
        assert everyone[0]["lastChargedOn"] is not None
        assert narrowed == everyone

    async def test_skips_lessons_before_the_student_joined(self, client, schedule, workspace):
        await schedule(3)

        assert (await client.get("/api/balances")).json() == []

    async def test_hides_the_balances_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/payments", json=payload)
        await client.post("/api/auth/login", json=other_tutor)

        assert (await client.get("/api/balances")).json() == []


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


async def record(client, payload, **overrides) -> dict:
    response = await client.post("/api/payments", json=payload | overrides)
    assert response.status_code == 201, response.text
    return response.json()


class TestAccess:
    async def test_hides_the_payments_from_another_tutor(
        self, client, signed_in, payload, other_tutor
    ):
        payment = await record(client, payload)
        await client.post("/api/auth/login", json=other_tutor)

        recorded = await client.post("/api/payments", json=payload)
        listed = (await client.get("/api/payments")).json()["content"]
        deleted = await client.delete(f"/api/payments/{payment['id']}")

        assert (recorded.status_code, listed, deleted.status_code) == (404, [], 404)
        await client.post("/api/auth/login", json=signed_in)
        assert [item["id"] for item in (await client.get("/api/payments")).json()["content"]] == [
            payment["id"]
        ]

    @pytest.mark.parametrize("path", ["/api/payments", "/api/balances"])
    async def test_a_foreign_student_filters_like_an_unknown_one(
        self, client, payload, roster_entry, other_tutor, path
    ):
        await record(client, payload)
        await client.post("/api/auth/login", json=other_tutor)

        foreign, unknown = [
            await client.get(path, params={"tutorStudentId": entry_id})
            for entry_id in (roster_entry, uuid4())
        ]

        assert (foreign.status_code, foreign.json()) == (200, unknown.json())

    async def test_is_tutor_only(self, client, payload, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        codes = [
            (await client.post("/api/payments", json=payload)).status_code,
            (await client.get("/api/payments")).status_code,
            (await client.delete(f"/api/payments/{uuid4()}")).status_code,
        ]

        assert codes == [403, 403, 403]


class TestRecordPayment:
    async def test_records_a_payment_and_stores_an_empty_note_as_none(
        self, client, payload, roster_entry
    ):
        body = await record(client, payload, note="for November")
        without_note = await record(client, payload, note="")

        assert body == {
            "id": ANY,
            "tutorStudentId": roster_entry,
            "amount": "200.00",
            "currency": "PLN",
            "method": "CASH",
            "paidOn": "2026-11-05",
            "note": "for November",
            "createdAt": ANY,
        }
        assert body["createdAt"].endswith("Z")
        assert without_note["note"] is None

    async def test_records_a_payment_for_an_archived_student(self, client, payload, roster_entry):
        await client.patch(f"/api/students/{roster_entry}/archive")

        await record(client, payload)

    async def test_rejects_an_invalid_payment(self, client, payload):
        future = (utcnow() + timedelta(days=2)).date().isoformat()
        invalid = {
            "zero-amount": {"amount": "0"},
            "negative-amount": {"amount": "-5.00"},
            "fractional-cent": {"amount": "1.001"},
            "unknown-method": {"method": "BLIK"},
            "future-date": {"paidOn": future},
        }

        codes = {
            case: (await client.post("/api/payments", json=payload | body)).status_code
            for case, body in invalid.items()
        }

        assert codes == dict.fromkeys(invalid, 400)
        assert (await client.get("/api/payments")).json()["totalElements"] == 0


class TestGetPayments:
    async def test_lists_the_newest_payment_first(self, client, payload):
        older = await record(client, payload, paidOn="2026-11-01")
        newer = await record(client, payload, paidOn="2026-11-09")

        body = (await client.get("/api/payments")).json()

        assert [item["id"] for item in body["content"]] == [newer["id"], older["id"]]
        assert body["totalElements"] == 2

    async def test_filters_by_range_and_method(self, client, payload, roster_entry):
        match = await record(client, payload, paidOn="2026-11-05", method="CARD")
        await record(client, payload, paidOn="2026-10-30", method="CARD")
        await record(client, payload, paidOn="2026-11-05", method="CASH")

        body = (
            await client.get(
                "/api/payments",
                params={
                    "tutorStudentId": roster_entry,
                    "from": "2026-11-01",
                    "to": "2026-11-30",
                    "method": "CARD",
                },
            )
        ).json()

        assert [item["id"] for item in body["content"]] == [match["id"]]

    async def test_rejects_an_inverted_range(self, client, signed_in):
        response = await client.get(
            "/api/payments", params={"from": "2026-11-30", "to": "2026-11-01"}
        )

        assert response.status_code == 400


class TestDeletePayment:
    async def test_removes_the_payment(self, client, payload):
        payment = await record(client, payload)

        response = await client.delete(f"/api/payments/{payment['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/payments")).json()["content"] == []
