from datetime import timedelta

import pytest

from lumen.shared.domain.mixins import utcnow


async def record(client, payload, **overrides) -> dict:
    response = await client.post("/api/payments", json=payload | overrides)
    assert response.status_code == 201, response.text
    return response.json()


class TestRecordPayment:
    async def test_records_a_payment(self, client, payload, roster_entry):
        body = await record(client, payload, note="for November")

        assert body["tutorStudentId"] == roster_entry
        assert body["amount"] == "200.00"
        assert body["currency"] == "PLN"
        assert body["method"] == "CASH"
        assert body["paidOn"] == "2026-11-05"
        assert body["note"] == "for November"
        assert body["createdAt"].endswith("Z")

    async def test_records_a_payment_for_an_archived_student(self, client, payload, roster_entry):
        await client.patch(f"/api/students/{roster_entry}/archive")

        await record(client, payload)

    async def test_stores_an_empty_note_as_none(self, client, payload):
        assert (await record(client, payload, note=""))["note"] is None

    @pytest.mark.parametrize("amount", ["0", "-5.00", "1.001"])
    async def test_rejects_an_unusable_amount(self, client, payload, amount):
        response = await client.post("/api/payments", json=payload | {"amount": amount})

        assert response.status_code == 400

    async def test_rejects_an_unknown_method(self, client, payload):
        response = await client.post("/api/payments", json=payload | {"method": "BLIK"})

        assert response.status_code == 400

    async def test_rejects_a_future_date(self, client, payload):
        future = (utcnow() + timedelta(days=2)).date().isoformat()

        response = await client.post("/api/payments", json=payload | {"paidOn": future})

        assert response.status_code == 400

    async def test_answers_404_for_another_tutors_student(self, client, payload, other_tutor):
        await client.post("/api/auth/login", json=other_tutor)

        response = await client.post("/api/payments", json=payload)

        assert response.status_code == 404

    async def test_is_tutor_only(self, client, payload, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.post("/api/payments", json=payload)

        assert response.status_code == 403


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

    async def test_hides_the_payments_of_another_tutor(self, client, payload, other_tutor):
        await record(client, payload)
        await client.post("/api/auth/login", json=other_tutor)

        assert (await client.get("/api/payments")).json()["content"] == []


class TestDeletePayment:
    async def test_removes_the_payment(self, client, payload):
        payment = await record(client, payload)

        response = await client.delete(f"/api/payments/{payment['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/payments")).json()["content"] == []

    async def test_answers_404_for_another_tutors_payment(self, client, payload, other_tutor):
        payment = await record(client, payload)
        await client.post("/api/auth/login", json=other_tutor)

        response = await client.delete(f"/api/payments/{payment['id']}")

        assert response.status_code == 404
