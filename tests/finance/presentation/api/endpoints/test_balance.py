from datetime import timedelta

import pytest

from lumen.shared.domain.mixins import utcnow


@pytest.fixture
async def workspace(client, roster_entry) -> dict:
    workspace = (
        await client.post(
            "/api/workspaces", json={"name": "Math", "lessonPrice": "90.00", "currency": "PLN"}
        )
    ).json()
    await client.post(
        f"/api/workspaces/{workspace['id']}/students", json={"tutorStudentId": roster_entry}
    )
    return workspace


@pytest.fixture
def schedule(client, workspace):
    async def run(days_ago: int, **overrides) -> dict:
        start = (utcnow() - timedelta(days=days_ago)).isoformat()
        payload = {"workspaceId": workspace["id"], "scheduledStart": start, "durationMinutes": 60}
        response = await client.post("/api/lessons", json=payload | overrides)
        assert response.status_code == 201, response.text
        return response.json()

    return run


@pytest.fixture
async def charged_lessons(schedule, backdate_memberships) -> list[dict]:
    lessons = [await schedule(days_ago) for days_ago in (3, 2)]
    await backdate_memberships(utcnow() - timedelta(days=30))
    return lessons


class TestGetBalances:
    async def test_balances_payments_against_past_lessons(
        self, client, payload, roster_entry, charged_lessons
    ):
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post("/api/payments", json=payload | {"amount": "100.00", "paidOn": paid_on})

        body = (await client.get("/api/balances")).json()

        assert body == [
            {
                "tutorStudentId": roster_entry,
                "currency": "PLN",
                "charged": "180.00",
                "paid": "100.00",
                "balance": "-80.00",
                "lastChargedOn": body[0]["lastChargedOn"],
                "lastPaidOn": paid_on,
            }
        ]
        assert body[0]["lastChargedOn"] is not None

    async def test_skips_an_absence_without_charge(self, client, roster_entry, charged_lessons):
        await client.put(
            f"/api/lessons/{charged_lessons[0]['id']}/attendance/{roster_entry}",
            json={"status": "ABSENT", "chargeable": False, "notified": True},
        )

        [row] = (await client.get("/api/balances")).json()

        assert row["charged"] == "90.00"

    async def test_charges_a_late_cancellation(self, client, schedule, charged_lessons):
        cancelled = await schedule(1)
        await client.patch(
            f"/api/lessons/{cancelled['id']}/status",
            json={"status": "CANCELLED", "chargeable": True},
        )

        [row] = (await client.get("/api/balances")).json()

        assert row["charged"] == "270.00"

    async def test_skips_lessons_before_the_student_joined(self, client, schedule, workspace):
        await schedule(3)

        assert (await client.get("/api/balances")).json() == []

    async def test_reports_a_prepayment(self, client, payload, roster_entry):
        await client.post("/api/payments", json=payload)

        [row] = (await client.get("/api/balances", params={"tutorStudentId": roster_entry})).json()

        assert row["balance"] == "200.00"
        assert row["lastChargedOn"] is None

    async def test_hides_the_balances_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/payments", json=payload)
        await client.post("/api/auth/login", json=other_tutor)

        assert (await client.get("/api/balances")).json() == []
