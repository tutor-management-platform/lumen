from datetime import timedelta
from decimal import Decimal
from unittest.mock import ANY
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from lumen.shared.domain.mixins import utcnow

WARSAW = ZoneInfo("Europe/Warsaw")
EXCUSED = {"status": "ABSENT", "chargeable": False, "notified": True}
CANCELLED_WITH_PAYMENT = {"status": "CANCELLED", "chargeable": True}


class TestGetBalances:
    # GIVEN charged lessons, an excused absence, a cancelled lesson and a payment
    # WHEN the tutor opens the balances of everyone and of this student
    # THEN both show the same balance, where only the two charged lessons count
    async def test_balances_payments_against_charged_lessons_only(
        self, client, payload, roster_entry, schedule, charged_lessons
    ):
        await schedule(40)
        absent, _ = charged_lessons
        await client.put(
            f"/api/v1/lessons/{absent['id']}/attendance/{roster_entry}",
            json={"status": "ABSENT", "chargeable": False, "notified": True},
        )
        cancelled = await schedule(1)
        await client.patch(
            f"/api/v1/lessons/{cancelled['id']}/status",
            json={"status": "CANCELLED", "chargeable": True},
        )
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post(
            "/api/v1/payments", json=payload | {"amount": "100.00", "paidOn": paid_on}
        )

        everyone = (await client.get("/api/v1/balances")).json()["data"]
        narrowed = (
            await client.get("/api/v1/balances", params={"tutorStudentId": roster_entry})
        ).json()["data"]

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

    # GIVEN a class with charged lessons
    # WHEN the tutor archives the class
    # THEN the balance of the student stays the same
    async def test_keeps_the_balance_when_the_class_is_archived(
        self, client, charged_lessons, workspace
    ):
        before = (await client.get("/api/v1/balances")).json()["data"]

        archived = await client.patch(f"/api/v1/workspaces/{workspace['id']}/archive")

        assert archived.status_code == 204
        assert before[0]["charged"] == "180.00"
        assert (await client.get("/api/v1/balances")).json()["data"] == before

    # GIVEN a class with charged lessons, and another class of the student with a lesson ahead
    # WHEN the tutor deletes both classes
    # THEN only the other class is deleted, and the balance of the student stays the same
    async def test_keeps_the_balance_when_another_class_is_deleted(
        self, client, charged_lessons, workspace, roster_entry, schedule
    ):
        other = (await client.post("/api/v1/workspaces", json={"name": "Art"})).json()["data"]
        await client.post(
            f"/api/v1/workspaces/{other['id']}/students", json={"tutorStudentId": roster_entry}
        )
        await schedule(-1, workspaceId=other["id"], price="50.00", currency="PLN")
        before = (await client.get("/api/v1/balances")).json()["data"]

        deleted = await client.delete(f"/api/v1/workspaces/{other['id']}")
        refused = await client.delete(f"/api/v1/workspaces/{workspace['id']}")

        assert (deleted.status_code, refused.status_code) == (204, 409)
        assert before[0]["charged"] == "180.00"
        assert (await client.get("/api/v1/balances")).json()["data"] == before

    # GIVEN a lesson that took place before the student joined the workspace
    # WHEN the tutor opens the balances
    # THEN the list is empty
    async def test_skips_lessons_before_the_student_joined(self, client, schedule, workspace):
        await schedule(3)

        assert (await client.get("/api/v1/balances")).json()["data"] == []

    # GIVEN a student who was charged for two lessons and then removed from the class
    # WHEN the tutor marks the student absent without a charge at one of them
    # THEN the charge for this lesson is gone from the balance and from the monthly figures
    async def test_excuses_a_student_who_has_left_the_class(
        self, client, roster_entry, workspace, charged_lessons
    ):
        await client.delete(f"/api/v1/workspaces/{workspace['id']}/students/{roster_entry}")
        [before] = (await client.get("/api/v1/balances")).json()["data"]

        response = await client.put(
            f"/api/v1/lessons/{charged_lessons[0]['id']}/attendance/{roster_entry}",
            json={"status": "ABSENT", "chargeable": False, "notified": True},
        )

        assert response.status_code == 200
        [after] = (await client.get("/api/v1/balances")).json()["data"]
        months = (await client.get("/api/v1/finance/monthly")).json()["data"]
        assert (before["charged"], after["charged"]) == ("180.00", "90.00")
        assert sum(Decimal(row["earned"]) for row in months) == Decimal("90.00")

    # GIVEN an excused student, one who is absent but pays, and one without a mark
    # WHEN the tutor cancels their lesson with payment, after the marks or before them
    # THEN only the last two are charged, and the monthly income counts only them
    @pytest.mark.parametrize("marked_first", [True, False], ids=["marked-first", "cancelled-first"])
    async def test_excuses_a_student_from_a_lesson_cancelled_with_payment(
        self,
        client,
        workspace,
        roster_entry,
        add_to_roster,
        schedule,
        backdate_memberships,
        marked_first,
    ):
        classmates = []
        for email in ("ann@lumen.io", "ben@lumen.io"):
            student = {"email": email, "password": "s3cret-password"}
            await client.post(
                "/api/v1/auth/register", json=student | {"fullName": "Classmate", "role": "STUDENT"}
            )
            classmates.append(await add_to_roster(student))
            await client.post(
                f"/api/v1/workspaces/{workspace['id']}/students",
                json={"tutorStudentId": classmates[-1]},
            )
        await backdate_memberships(utcnow() - timedelta(days=30))
        lesson_url = f"/api/v1/lessons/{(await schedule(2))['id']}"
        changes = [
            ("PUT", f"/attendance/{roster_entry}", EXCUSED),
            ("PUT", f"/attendance/{classmates[0]}", EXCUSED | {"chargeable": True}),
            ("PATCH", "/status", CANCELLED_WITH_PAYMENT),
        ]

        for method, path, body in changes if marked_first else reversed(changes):
            response = await client.request(method, lesson_url + path, json=body)
            assert response.status_code == 200

        balances = (await client.get("/api/v1/balances")).json()["data"]
        months = (await client.get("/api/v1/finance/monthly")).json()["data"]
        assert {row["tutorStudentId"]: row["charged"] for row in balances} == dict.fromkeys(
            classmates, "90.00"
        )
        assert sum(Decimal(row["earned"]) for row in months) == Decimal("180.00")

    # GIVEN a lesson cancelled with payment and a student excused from it
    # WHEN the tutor takes the absence back
    # THEN the student is charged for the lesson
    async def test_charges_a_student_who_is_no_longer_excused(
        self, client, roster_entry, charged_lessons
    ):
        lesson_url = f"/api/v1/lessons/{charged_lessons[0]['id']}"
        await client.patch(f"{lesson_url}/status", json=CANCELLED_WITH_PAYMENT)
        await client.put(f"{lesson_url}/attendance/{roster_entry}", json=EXCUSED)
        [before] = (await client.get("/api/v1/balances")).json()["data"]

        response = await client.delete(f"{lesson_url}/attendance/{roster_entry}")

        assert response.status_code == 204
        [after] = (await client.get("/api/v1/balances")).json()["data"]
        assert (before["charged"], after["charged"]) == ("90.00", "180.00")

    # GIVEN a payment of the tutor
    # WHEN another tutor opens the balances
    # THEN the list is empty
    async def test_hides_the_balances_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/v1/payments", json=payload)
        await client.post("/api/v1/auth/login", json=other_tutor)

        assert (await client.get("/api/v1/balances")).json()["data"] == []


class TestGetMonthlyFigures:
    # GIVEN two charged lessons and a payment of 100 PLN
    # WHEN the tutor opens the figures for a year and for three months
    # THEN the months go in order with the right totals and end with the current month
    async def test_sets_the_received_against_the_earned_month_by_month(
        self, client, payload, charged_lessons
    ):
        paid_on = (utcnow() - timedelta(days=1)).date().isoformat()
        await client.post(
            "/api/v1/payments", json=payload | {"amount": "100.00", "paidOn": paid_on}
        )
        current_month = utcnow().astimezone(WARSAW).date().replace(day=1).isoformat()

        year = (await client.get("/api/v1/finance/monthly")).json()["data"]
        quarter = (await client.get("/api/v1/finance/monthly", params={"months": 3})).json()["data"]

        assert len(year) == 12
        assert {row["currency"] for row in year} == {"PLN"}
        assert [row["month"] for row in year] == sorted(row["month"] for row in year)
        assert sum(Decimal(row["earned"]) for row in year) == Decimal("180.00")
        assert sum(Decimal(row["received"]) for row in year) == Decimal("100.00")
        assert (len(quarter), quarter[-1]["month"]) == (3, current_month)

    # GIVEN a tutor without lessons and payments
    # WHEN the tutor opens the monthly figures
    # THEN the list is empty
    async def test_answers_nothing_without_money(self, client, signed_in):
        assert (await client.get("/api/v1/finance/monthly")).json()["data"] == []

    # GIVEN a signed-in tutor
    # WHEN the tutor asks for the figures of 0 or 25 months
    # THEN the API answers 400
    async def test_rejects_an_unusable_number_of_months(self, client, signed_in):
        codes = [
            (await client.get("/api/v1/finance/monthly", params={"months": months})).status_code
            for months in (0, 25)
        ]

        assert codes == [400, 400]

    # GIVEN a payment of the tutor
    # WHEN another tutor opens the monthly figures
    # THEN the list is empty
    async def test_hides_the_figures_of_another_tutor(self, client, payload, other_tutor):
        await client.post("/api/v1/payments", json=payload)
        await client.post("/api/v1/auth/login", json=other_tutor)

        assert (await client.get("/api/v1/finance/monthly")).json()["data"] == []

    # GIVEN a signed-in student
    # WHEN the student opens the monthly figures and the balances
    # THEN the API answers 403 to both
    async def test_is_tutor_only(self, client, roster_entry, student_credentials):
        await client.post("/api/v1/auth/login", json=student_credentials)

        codes = [
            (await client.get("/api/v1/finance/monthly")).status_code,
            (await client.get("/api/v1/balances")).status_code,
        ]

        assert codes == [403, 403]


async def record(client, payload, **overrides) -> dict:
    response = await client.post("/api/v1/payments", json=payload | overrides)
    assert response.status_code == 201, response.text
    return response.json()["data"]


class TestAccess:
    # GIVEN a recorded payment of the tutor
    # WHEN another tutor records one for the same student, lists the payments and deletes it
    # THEN the API answers 404, an empty list and 404, and the payment stays
    async def test_hides_the_payments_from_another_tutor(
        self, client, signed_in, payload, other_tutor
    ):
        payment = await record(client, payload)
        await client.post("/api/v1/auth/login", json=other_tutor)

        recorded = await client.post("/api/v1/payments", json=payload)
        listed = (await client.get("/api/v1/payments")).json()["data"]["content"]
        deleted = await client.delete(f"/api/v1/payments/{payment['id']}")

        assert (recorded.status_code, listed, deleted.status_code) == (404, [], 404)
        await client.post("/api/v1/auth/login", json=signed_in)
        assert [
            item["id"] for item in (await client.get("/api/v1/payments")).json()["data"]["content"]
        ] == [payment["id"]]

    # GIVEN a payment for a student of the tutor
    # WHEN another tutor filters by this student and by an unknown one
    # THEN both answers are the same
    @pytest.mark.parametrize("path", ["/api/v1/payments", "/api/v1/balances"])
    async def test_a_foreign_student_filters_like_an_unknown_one(
        self, client, payload, roster_entry, other_tutor, path
    ):
        await record(client, payload)
        await client.post("/api/v1/auth/login", json=other_tutor)

        foreign, unknown = [
            await client.get(path, params={"tutorStudentId": entry_id})
            for entry_id in (roster_entry, uuid4())
        ]

        assert (foreign.status_code, foreign.json()["data"]) == (200, unknown.json()["data"])

    # GIVEN a signed-in student
    # WHEN the student records, lists and deletes payments
    # THEN the API answers 403 to all three
    async def test_is_tutor_only(self, client, payload, student_credentials):
        await client.post("/api/v1/auth/login", json=student_credentials)

        codes = [
            (await client.post("/api/v1/payments", json=payload)).status_code,
            (await client.get("/api/v1/payments")).status_code,
            (await client.delete(f"/api/v1/payments/{uuid4()}")).status_code,
        ]

        assert codes == [403, 403, 403]


class TestRecordPayment:
    # GIVEN a student of the tutor
    # WHEN the tutor records a payment with a note and one with an empty note
    # THEN the first is returned with every field, and the second has no note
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

    # GIVEN an archived student
    # WHEN the tutor records a payment for this student
    # THEN the payment is created
    async def test_records_a_payment_for_an_archived_student(self, client, payload, roster_entry):
        await client.patch(f"/api/v1/students/{roster_entry}/archive")

        await record(client, payload)

    # GIVEN a student of the tutor
    # WHEN the tutor sends a payment with a wrong amount, currency, method or date
    # THEN the API answers 400 to each, and nothing is stored
    async def test_rejects_an_invalid_payment(self, client, payload):
        future = (utcnow() + timedelta(days=2)).date().isoformat()
        invalid = {
            "zero-amount": {"amount": "0"},
            "negative-amount": {"amount": "-5.00"},
            "fractional-cent": {"amount": "1.001"},
            "unknown-currency": {"currency": "XYZ"},
            "unknown-method": {"method": "BLIK"},
            "future-date": {"paidOn": future},
        }

        codes = {
            case: (await client.post("/api/v1/payments", json=payload | body)).status_code
            for case, body in invalid.items()
        }

        assert codes == dict.fromkeys(invalid, 400)
        assert (await client.get("/api/v1/payments")).json()["data"]["totalElements"] == 0


class TestGetPayments:
    # GIVEN two payments with different dates
    # WHEN the tutor lists the payments
    # THEN the newer one comes first, and the total is two
    async def test_lists_the_newest_payment_first(self, client, payload):
        older = await record(client, payload, paidOn="2026-11-01")
        newer = await record(client, payload, paidOn="2026-11-09")

        body = (await client.get("/api/v1/payments")).json()["data"]

        assert [item["id"] for item in body["content"]] == [newer["id"], older["id"]]
        assert body["totalElements"] == 2

    # GIVEN payments that differ in the date or the method
    # WHEN the tutor filters by the student, a range of dates and a method
    # THEN only the payment that matches is returned
    async def test_filters_by_range_and_method(self, client, payload, roster_entry):
        match = await record(client, payload, paidOn="2026-11-05", method="CARD")
        await record(client, payload, paidOn="2026-10-30", method="CARD")
        await record(client, payload, paidOn="2026-11-05", method="CASH")

        body = (
            await client.get(
                "/api/v1/payments",
                params={
                    "tutorStudentId": roster_entry,
                    "from": "2026-11-01",
                    "to": "2026-11-30",
                    "method": "CARD",
                },
            )
        ).json()["data"]

        assert [item["id"] for item in body["content"]] == [match["id"]]

    # GIVEN a signed-in tutor
    # WHEN the tutor asks for the payments of a range that ends before it starts
    # THEN the API answers 400
    async def test_rejects_an_inverted_range(self, client, signed_in):
        response = await client.get(
            "/api/v1/payments", params={"from": "2026-11-30", "to": "2026-11-01"}
        )

        assert response.status_code == 400


class TestDeletePayment:
    # GIVEN a recorded payment
    # WHEN the tutor deletes it
    # THEN the API answers 204, and the list is empty
    async def test_removes_the_payment(self, client, payload):
        payment = await record(client, payload)

        response = await client.delete(f"/api/v1/payments/{payment['id']}")

        assert response.status_code == 204
        assert (await client.get("/api/v1/payments")).json()["data"]["content"] == []
