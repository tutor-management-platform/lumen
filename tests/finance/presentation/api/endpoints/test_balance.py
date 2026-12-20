from datetime import timedelta

from lumen.shared.domain.mixins import utcnow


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
