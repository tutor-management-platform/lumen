from uuid import uuid4

import pytest


class TestAddStudent:
    async def test_creates_the_entry(self, client, student_account):
        response = await client.post("/api/students", json={"studentId": student_account})

        assert response.status_code == 201
        body = response.json()
        assert body["studentId"] == student_account
        assert body["fullName"] == "John Doe"
        assert body["email"] == "john@lumen.io"
        assert body["status"] == "ACTIVE"
        assert body["notes"] is None
        assert body["customLessonPrice"] is None

    async def test_accepts_an_email_instead_of_an_id(self, client, student_account):
        response = await client.post("/api/students", json={"email": "john@lumen.io"})

        assert response.status_code == 201
        assert response.json()["studentId"] == student_account

    async def test_serialises_the_timestamps_as_utc(self, client, student_account):
        body = (await client.post("/api/students", json={"studentId": student_account})).json()

        assert body["createdAt"].endswith("Z")
        assert body["updatedAt"].endswith("Z")

    async def test_rejects_an_empty_body(self, client, signed_in):
        assert (await client.post("/api/students", json={})).status_code == 400

    async def test_rejects_an_unknown_student(self, client, signed_in):
        response = await client.post("/api/students", json={"studentId": str(uuid4())})

        assert response.status_code == 404

    async def test_rejects_a_tutor(self, client, signed_in):
        response = await client.post("/api/students", json={"email": signed_in["email"]})

        assert response.status_code == 400

    async def test_rejects_a_duplicate(self, client, roster_entry, student_account):
        response = await client.post("/api/students", json={"studentId": student_account})

        assert response.status_code == 409

    async def test_rejects_an_anonymous_caller(self, client, app):
        assert (await client.post("/api/students", json={})).status_code == 401

    async def test_rejects_a_student_caller(self, client, student_account, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.post("/api/students", json={"studentId": student_account})

        assert response.status_code == 403


class TestGetStudents:
    async def test_returns_a_page(self, client, roster_entry):
        response = await client.get("/api/students")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        assert body["totalPages"] == 1
        assert body["page"] == 0
        assert body["size"] == 20
        assert body["content"][0]["id"] == roster_entry["id"]

    async def test_returns_an_empty_page_for_a_fresh_tutor(self, client, signed_in):
        body = (await client.get("/api/students")).json()

        assert body["content"] == []
        assert body["totalElements"] == 0

    @pytest.mark.parametrize("value", ["ACTIVE", "active", "Active"])
    async def test_accepts_any_casing_on_the_status_filter(self, client, roster_entry, value):
        response = await client.get("/api/students", params={"status": value})

        assert response.status_code == 200
        assert response.json()["totalElements"] == 1

    async def test_filters_out_the_other_status(self, client, roster_entry):
        body = (await client.get("/api/students", params={"status": "ARCHIVED"})).json()

        assert body["totalElements"] == 0

    async def test_rejects_an_unknown_status(self, client, signed_in):
        assert (await client.get("/api/students", params={"status": "GONE"})).status_code == 400

    async def test_honours_the_page_size(self, client, roster_entry):
        body = (await client.get("/api/students", params={"page": 1, "size": 1})).json()

        assert body["content"] == []
        assert body["totalElements"] == 1

    async def test_rejects_an_anonymous_caller(self, client, app):
        assert (await client.get("/api/students")).status_code == 401


class TestGetStudent:
    async def test_returns_the_entry(self, client, roster_entry):
        response = await client.get(f"/api/students/{roster_entry['id']}")

        assert response.status_code == 200
        assert response.json()["id"] == roster_entry["id"]

    async def test_answers_404_for_an_unknown_entry(self, client, signed_in):
        assert (await client.get(f"/api/students/{uuid4()}")).status_code == 404

    async def test_answers_404_for_another_tutors_entry(self, client, roster_entry):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=other)

        response = await client.get(f"/api/students/{roster_entry['id']}")

        assert response.status_code == 404


class TestUpdateStudent:
    async def test_writes_the_notes_and_price(self, client, roster_entry):
        response = await client.patch(
            f"/api/students/{roster_entry['id']}",
            json={"notes": "Prefers evenings", "customLessonPrice": "120.00", "currency": "PLN"},
        )

        assert response.status_code == 204
        body = (await client.get(f"/api/students/{roster_entry['id']}")).json()
        assert body["notes"] == "Prefers evenings"
        assert body["customLessonPrice"] == "120.00"
        assert body["currency"] == "PLN"

    async def test_clears_the_fields_left_out(self, client, roster_entry):
        await client.patch(
            f"/api/students/{roster_entry['id']}",
            json={"notes": "Prefers evenings", "customLessonPrice": "120.00", "currency": "PLN"},
        )

        await client.patch(f"/api/students/{roster_entry['id']}", json={})

        body = (await client.get(f"/api/students/{roster_entry['id']}")).json()
        assert body["notes"] is None
        assert body["customLessonPrice"] is None

    async def test_rejects_a_price_without_a_currency(self, client, roster_entry):
        response = await client.patch(
            f"/api/students/{roster_entry['id']}", json={"customLessonPrice": "120.00"}
        )

        assert response.status_code == 400

    async def test_rejects_a_currency_without_a_price(self, client, roster_entry):
        response = await client.patch(
            f"/api/students/{roster_entry['id']}", json={"currency": "PLN"}
        )

        assert response.status_code == 400

    async def test_rejects_an_unknown_currency(self, client, roster_entry):
        response = await client.patch(
            f"/api/students/{roster_entry['id']}",
            json={"customLessonPrice": "120.00", "currency": "XYZ"},
        )

        assert response.status_code == 400

    async def test_answers_404_for_an_unknown_entry(self, client, signed_in):
        assert (await client.patch(f"/api/students/{uuid4()}", json={})).status_code == 404


class TestArchiveAndActivate:
    async def test_archives_the_entry(self, client, roster_entry):
        response = await client.patch(f"/api/students/{roster_entry['id']}/archive")

        assert response.status_code == 204
        body = (await client.get(f"/api/students/{roster_entry['id']}")).json()
        assert body["status"] == "ARCHIVED"

    async def test_rejects_archiving_twice(self, client, roster_entry):
        await client.patch(f"/api/students/{roster_entry['id']}/archive")

        response = await client.patch(f"/api/students/{roster_entry['id']}/archive")

        assert response.status_code == 409

    async def test_activates_an_archived_entry(self, client, roster_entry):
        await client.patch(f"/api/students/{roster_entry['id']}/archive")

        response = await client.patch(f"/api/students/{roster_entry['id']}/activate")

        assert response.status_code == 204
        body = (await client.get(f"/api/students/{roster_entry['id']}")).json()
        assert body["status"] == "ACTIVE"

    async def test_rejects_activating_an_active_entry(self, client, roster_entry):
        response = await client.patch(f"/api/students/{roster_entry['id']}/activate")

        assert response.status_code == 409

    async def test_answers_404_for_an_unknown_entry(self, client, signed_in):
        assert (await client.patch(f"/api/students/{uuid4()}/archive")).status_code == 404
