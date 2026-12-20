from uuid import uuid4

import pytest


class TestAddStudent:
    async def test_adding_a_student_directly_is_gone(self, client, student_account):
        response = await client.post("/api/students", json={"studentId": student_account})

        assert response.status_code == 405

    async def test_an_accepted_invitation_serialises_the_timestamps_as_utc(self, roster_entry):
        assert roster_entry["createdAt"].endswith("Z")
        assert roster_entry["updatedAt"].endswith("Z")


class TestGetStudents:
    async def test_returns_a_page(self, client, roster_entry):
        response = await client.get("/api/students")

        body = response.json()
        assert response.status_code == 200
        assert {key: body[key] for key in ("totalElements", "totalPages", "page", "size")} == {
            "totalElements": 1,
            "totalPages": 1,
            "page": 0,
            "size": 20,
        }
        assert [entry["id"] for entry in body["content"]] == [roster_entry["id"]]

    async def test_filters_by_status_in_any_casing(self, client, roster_entry):
        totals = {
            value: (await client.get("/api/students", params={"status": value})).json()[
                "totalElements"
            ]
            for value in ("ACTIVE", "active", "Active", "ARCHIVED")
        }

        assert totals == {"ACTIVE": 1, "active": 1, "Active": 1, "ARCHIVED": 0}

    async def test_rejects_an_unknown_status(self, client, signed_in):
        assert (await client.get("/api/students", params={"status": "GONE"})).status_code == 400

    async def test_honours_the_page_size(self, client, roster_entry):
        body = (await client.get("/api/students", params={"page": 1, "size": 1})).json()

        assert body["content"] == []
        assert body["totalElements"] == 1


class TestGetStudent:
    async def test_returns_the_entry(self, client, roster_entry):
        response = await client.get(f"/api/students/{roster_entry['id']}")

        assert response.status_code == 200
        assert response.json()["id"] == roster_entry["id"]


ROUTES = [
    ("GET", "/api/students/{id}"),
    ("PATCH", "/api/students/{id}"),
    ("PATCH", "/api/students/{id}/archive"),
    ("PATCH", "/api/students/{id}/activate"),
]


class TestTenantIsolation:
    async def test_unknown_ids_answer_404(self, client, signed_in):
        statuses = {
            f"{method} {url}": (
                await client.request(method, url.format(id=uuid4()), json={})
            ).status_code
            for method, url in ROUTES
        }

        assert statuses == {f"{method} {url}": 404 for method, url in ROUTES}

    async def test_another_tutors_entry_answers_404_and_stays_unchanged(
        self, client, signed_in, roster_entry
    ):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=other)

        statuses = {
            f"{method} {url}": (
                await client.request(method, url.format(id=roster_entry["id"]), json={})
            ).status_code
            for method, url in ROUTES
        }
        await client.post("/api/auth/login", json=signed_in)
        stored = (await client.get(f"/api/students/{roster_entry['id']}")).json()

        assert statuses == {f"{method} {url}": 404 for method, url in ROUTES}
        assert stored["status"] == "ACTIVE"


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

    @pytest.mark.parametrize(
        "payload",
        [{"customLessonPrice": "120.00"}, {"currency": "PLN"}],
        ids=["price-without-currency", "currency-without-price"],
    )
    async def test_rejects_half_a_price(self, client, roster_entry, payload):
        response = await client.patch(f"/api/students/{roster_entry['id']}", json=payload)

        assert response.status_code == 400


class TestArchiveAndActivate:
    async def test_archives_and_reactivates_the_entry(self, client, roster_entry):
        url = f"/api/students/{roster_entry['id']}"

        archived = await client.patch(f"{url}/archive")
        archived_status = (await client.get(url)).json()["status"]
        archived_twice = await client.patch(f"{url}/archive")
        activated = await client.patch(f"{url}/activate")
        active_status = (await client.get(url)).json()["status"]
        activated_twice = await client.patch(f"{url}/activate")

        assert (archived.status_code, archived_status, archived_twice.status_code) == (
            204,
            "ARCHIVED",
            409,
        )
        assert (activated.status_code, active_status, activated_twice.status_code) == (
            204,
            "ACTIVE",
            409,
        )
