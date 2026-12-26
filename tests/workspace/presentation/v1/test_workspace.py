from unittest.mock import ANY
from uuid import uuid4

import pytest

from ..conftest import outcomes


def routes(workspace_id, tutor_student_id, material_id) -> list[tuple[str, str, dict | None]]:
    base = f"/api/workspaces/{workspace_id}"
    return [
        ("GET", base, None),
        ("PATCH", base, {"name": "Physics"}),
        ("PATCH", f"{base}/archive", None),
        ("PATCH", f"{base}/activate", None),
        ("POST", f"{base}/students", {"tutorStudentId": tutor_student_id}),
        ("GET", f"{base}/students", None),
        ("DELETE", f"{base}/students/{tutor_student_id}", None),
        ("POST", f"{base}/materials", {"materialId": material_id}),
        ("GET", f"{base}/materials", None),
        ("DELETE", f"{base}/materials/{material_id}", None),
    ]


async def answers(client, table, expected: int) -> tuple[dict[str, int], dict[str, int]]:
    actual = {
        f"{method} {path}": (await client.request(method, path, json=body)).status_code
        for method, path, body in table
    }
    return actual, dict.fromkeys(actual, expected)


class TestAccess:
    async def test_hides_a_missing_or_foreign_workspace_on_every_route(
        self,
        client,
        signed_in,
        workspace_with_member,
        workspace_with_material,
        rostered_student,
        material,
    ):
        workspace_id = workspace_with_member["id"]
        missing = routes(uuid4(), rostered_student, material["id"])
        actual, expected = await answers(client, missing, 404)
        assert actual == expected

        eve = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=eve | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=eve)
        foreign = routes(workspace_id, rostered_student, material["id"])
        actual, expected = await answers(client, foreign, 404)
        assert actual == expected

        await client.post("/api/auth/login", json=signed_in)
        stored = (await client.get(f"/api/workspaces/{workspace_id}")).json()
        members = (await client.get(f"/api/workspaces/{workspace_id}/students")).json()
        materials = (await client.get(f"/api/workspaces/{workspace_id}/materials")).json()
        assert (stored["name"], stored["status"]) == ("Math", "ACTIVE")
        assert [member["tutorStudentId"] for member in members] == [rostered_student]
        assert [item["id"] for item in materials["content"]] == [material["id"]]

    async def test_a_foreign_workspace_reads_exactly_like_a_missing_one(
        self, client, workspace_with_member, rostered_student, material, other_tutor
    ):
        foreign, missing = workspace_with_member["id"], str(uuid4())

        answered = [
            await outcomes(
                client, routes(hidden, rostered_student, material["id"]), hidden, other_tutor
            )
            for hidden in (foreign, missing)
        ]

        assert answered[0] == answered[1]
        assert set(answered[0].values()) == {(404, "Workspace not found: <id>")}

    async def test_a_student_reads_a_workspace_out_of_reach_exactly_like_a_missing_one(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        never_joined = (await client.post("/api/workspaces", json={"name": "Physics"})).json()["id"]
        left = workspace_with_member["id"]
        await client.delete(f"/api/workspaces/{left}/students/{rostered_student}")
        await client.post("/api/auth/login", json=student_credentials)

        for hidden in (never_joined, left, str(uuid4())):
            table = [("GET", f"/api/workspaces/{hidden}", None)]
            assert await outcomes(client, table, hidden) == {
                "GET /api/workspaces/<id>": (404, "Workspace not found: <id>")
            }

    async def test_a_foreign_student_or_material_reads_exactly_like_a_missing_one(
        self,
        client,
        signed_in,
        workspace,
        student_credentials,
        student_account,
        add_to_roster,
        other_tutor,
    ):
        foreign_entry = await add_to_roster(student_credentials, other_tutor)
        foreign_material = (
            await client.post(
                "/api/materials",
                json={
                    "title": "Present perfect",
                    "fileName": "present-perfect.pdf",
                    "mimeType": "application/pdf",
                    "fileSizeBytes": 24_576,
                },
                headers=other_tutor,
            )
        ).json()["material"]["id"]
        await client.post("/api/auth/login", json=signed_in)
        students = f"/api/workspaces/{workspace['id']}/students"
        materials = f"/api/workspaces/{workspace['id']}/materials"

        for entry_id in (foreign_entry, str(uuid4())):
            table = [
                ("POST", students, {"tutorStudentId": entry_id}),
                ("DELETE", f"{students}/{entry_id}", None),
            ]
            assert await outcomes(client, table, entry_id) == {
                f"POST {students}": (404, "TutorStudent not found: <id>"),
                f"DELETE {students}/<id>": (404, "WorkspaceMembership not found: <id>"),
            }
        for material_id in (foreign_material, str(uuid4())):
            table = [
                ("POST", materials, {"materialId": material_id}),
                ("DELETE", f"{materials}/{material_id}", None),
            ]
            assert await outcomes(client, table, material_id) == {
                f"POST {materials}": (404, "Material not found: <id>"),
                f"DELETE {materials}/<id>": (204, ""),
            }

    async def test_refuses_a_student_on_every_route(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)
        table = [
            ("POST", "/api/workspaces", {"name": "Math"}),
            *(
                route
                for route in routes(workspace["id"], str(uuid4()), str(uuid4()))
                if route[:2] != ("GET", f"/api/workspaces/{workspace['id']}")
            ),
        ]

        actual, expected = await answers(client, table, 403)
        assert actual == expected


class TestCreateWorkspace:
    async def test_creates_the_workspace_with_every_field(self, client, signed_in):
        response = await client.post(
            "/api/workspaces",
            json={
                "name": "Math",
                "description": "Evening group",
                "lessonPrice": "150.00",
                "currency": "PLN",
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body == {
            "id": ANY,
            "tutorId": ANY,
            "name": "Math",
            "description": "Evening group",
            "lessonPrice": "150.00",
            "currency": "PLN",
            "status": "ACTIVE",
            "createdAt": ANY,
            "updatedAt": ANY,
        }
        assert body["createdAt"].endswith("Z")
        assert body["updatedAt"].endswith("Z")

    @pytest.mark.parametrize(
        "body",
        [{"name": "   "}, {"name": "Math", "lessonPrice": "150.00"}],
        ids=["blank-name", "price-without-currency"],
    )
    async def test_rejects_an_invalid_body(self, client, signed_in, body):
        assert (await client.post("/api/workspaces", json=body)).status_code == 400


class TestGetWorkspaces:
    async def test_returns_a_page_of_summaries(self, client, workspace):
        response = await client.get("/api/workspaces")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        assert body["content"] == [
            {"id": workspace["id"], "name": "Math", "description": None, "status": "ACTIVE"}
        ]

    async def test_pages_from_the_newest_workspace(self, client, workspace):
        await client.post("/api/workspaces", json={"name": "Physics"})

        body = (await client.get("/api/workspaces", params={"page": 1, "size": 1})).json()

        assert [item["id"] for item in body.pop("content")] == [workspace["id"]]
        assert body == {"page": 1, "size": 1, "totalElements": 2, "totalPages": 2}

    async def test_filters_by_status_in_any_casing(self, client, workspace):
        totals = [
            (await client.get("/api/workspaces", params={"status": value})).json()["totalElements"]
            for value in ("ACTIVE", "active", "Active", "ARCHIVED")
        ]

        assert totals == [1, 1, 1, 0]

    async def test_rejects_an_unknown_status(self, client, signed_in):
        assert (await client.get("/api/workspaces", params={"status": "GONE"})).status_code == 400

    async def test_lists_a_member_student_their_workspace_without_a_price(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get("/api/workspaces")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        assert body["content"][0] == {
            "id": workspace_with_member["id"],
            "name": "Math",
            "description": None,
            "status": "ACTIVE",
        }

    async def test_answers_an_empty_page_to_a_student_outside_every_workspace(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get("/api/workspaces")

        assert response.status_code == 200
        assert response.json()["totalElements"] == 0

    async def test_filters_a_students_workspaces_by_status(
        self, client, workspace_with_member, student_credentials
    ):
        await client.patch(f"/api/workspaces/{workspace_with_member['id']}/archive")
        await client.post("/api/auth/login", json=student_credentials)

        archived = (await client.get("/api/workspaces", params={"status": "ARCHIVED"})).json()
        active = (await client.get("/api/workspaces", params={"status": "ACTIVE"})).json()

        assert [item["id"] for item in archived["content"]] == [workspace_with_member["id"]]
        assert active["totalElements"] == 0

    async def test_hides_the_workspaces_of_a_tutor_who_archived_the_student(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        await client.patch(f"/api/students/{rostered_student}/archive")
        await client.post("/api/auth/login", json=student_credentials)

        assert (await client.get("/api/workspaces")).json()["totalElements"] == 0


class TestGetWorkspace:
    async def test_returns_the_workspace(self, client, workspace):
        response = await client.get(f"/api/workspaces/{workspace['id']}")

        assert response.status_code == 200
        assert response.json() == workspace

    async def test_keeps_the_full_workspace_for_its_tutor(self, client, workspace):
        body = (await client.get(f"/api/workspaces/{workspace['id']}")).json()

        assert {"tutorId", "lessonPrice", "currency"} <= set(body)
        assert "members" not in body

    async def test_shows_a_member_student_the_tutor_and_members_without_a_price(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get(f"/api/workspaces/{workspace_with_member['id']}")

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"id", "name", "description", "status", "tutor", "members"}
        assert body["tutor"]["fullName"] == "Ada Lovelace"
        assert set(body["tutor"]) == {"id", "fullName"}
        assert body["members"] == [{"fullName": "John Doe", "email": "john@lumen.io"}]

    async def test_lets_a_member_open_an_archived_workspace(
        self, client, workspace_with_member, student_credentials
    ):
        await client.patch(f"/api/workspaces/{workspace_with_member['id']}/archive")
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get(f"/api/workspaces/{workspace_with_member['id']}")

        assert response.status_code == 200
        assert response.json()["status"] == "ARCHIVED"

    async def test_answers_404_to_a_student_outside_the_workspace(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        assert (await client.get(f"/api/workspaces/{workspace['id']}")).status_code == 404

    async def test_answers_404_to_a_member_removed_from_the_workspace(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        await client.delete(
            f"/api/workspaces/{workspace_with_member['id']}/students/{rostered_student}"
        )
        await client.post("/api/auth/login", json=student_credentials)

        assert (
            await client.get(f"/api/workspaces/{workspace_with_member['id']}")
        ).status_code == 404

    async def test_keeps_the_member_roster_tutor_only(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get(f"/api/workspaces/{workspace_with_member['id']}/students")

        assert response.status_code == 403


class TestUpdateWorkspace:
    @pytest.mark.parametrize(
        ("payload", "expected"),
        [
            ({"name": "Physics"}, ("Physics", "Evening group", "200.00", "PLN")),
            ({"description": ""}, ("Math", "", "200.00", "PLN")),
            ({"description": None}, ("Math", None, "200.00", "PLN")),
            (
                {"lessonPrice": "0.00", "currency": "PLN"},
                ("Math", "Evening group", "0.00", "PLN"),
            ),
            ({"lessonPrice": None, "currency": None}, ("Math", "Evening group", None, None)),
        ],
        ids=[
            "name",
            "empty-description",
            "description-as-null",
            "zero-price",
            "price-as-null",
        ],
    )
    async def test_changes_only_the_fields_sent(self, client, workspace, payload, expected):
        """GIVEN a workspace with a description and a price
        WHEN the tutor sends some of the fields, with a value, empty or as null
        THEN these fields are written or cleared, and the others keep their value"""
        path = f"/api/workspaces/{workspace['id']}"
        await client.patch(
            path, json={"description": "Evening group", "lessonPrice": "200.00", "currency": "PLN"}
        )

        response = await client.patch(path, json=payload)

        assert response.status_code == 200
        body = response.json()
        assert body == (await client.get(path)).json()
        assert (
            body["name"],
            body["description"],
            body["lessonPrice"],
            body["currency"],
        ) == expected

    @pytest.mark.parametrize(
        "payload",
        [
            {"lessonPrice": "200.00"},
            {"currency": "PLN"},
            {"lessonPrice": None},
            {"currency": None},
        ],
        ids=[
            "price-without-currency",
            "currency-without-price",
            "null-price-without-currency",
            "null-currency-without-price",
        ],
    )
    async def test_rejects_half_a_price(self, client, workspace, payload):
        """GIVEN a workspace of the tutor
        WHEN the tutor sends the price or the currency without the other, with a value or as null
        THEN the API answers 400"""
        response = await client.patch(f"/api/workspaces/{workspace['id']}", json=payload)

        assert response.status_code == 400

    async def test_rejects_a_name_sent_as_null(self, client, workspace):
        """GIVEN a workspace of the tutor
        WHEN the tutor sends its name as null
        THEN the API answers 400"""
        response = await client.patch(f"/api/workspaces/{workspace['id']}", json={"name": None})

        assert response.status_code == 400


class TestArchiveAndActivate:
    async def test_archives_and_reactivates_the_workspace(self, client, workspace):
        path = f"/api/workspaces/{workspace['id']}"

        archived = await client.patch(f"{path}/archive")
        archived_again = await client.patch(f"{path}/archive")
        status_after_archive = (await client.get(path)).json()["status"]
        activated = await client.patch(f"{path}/activate")
        activated_again = await client.patch(f"{path}/activate")
        status_after_activate = (await client.get(path)).json()["status"]

        assert [
            archived.status_code,
            archived_again.status_code,
            status_after_archive,
            activated.status_code,
            activated_again.status_code,
            status_after_activate,
        ] == [204, 409, "ARCHIVED", 204, 409, "ACTIVE"]


class TestMembers:
    async def test_adds_and_lists_a_rostered_student(
        self, client, workspace, rostered_student, student_account
    ):
        path = f"/api/workspaces/{workspace['id']}/students"

        response = await client.post(path, json={"tutorStudentId": rostered_student})

        assert response.status_code == 201
        body = response.json()
        assert body == {
            "id": ANY,
            "tutorStudentId": rostered_student,
            "studentId": student_account,
            "fullName": "John Doe",
            "email": "john@lumen.io",
            "addedAt": ANY,
        }
        assert body["addedAt"].endswith("Z")
        assert (await client.get(path)).json() == [body]

    async def test_answers_404_for_an_unknown_roster_entry(self, client, workspace):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/students", json={"tutorStudentId": str(uuid4())}
        )

        assert response.status_code == 404

    async def test_rejects_an_archived_roster_entry(self, client, workspace, rostered_student):
        await client.patch(f"/api/students/{rostered_student}/archive")

        response = await client.post(
            f"/api/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": rostered_student},
        )

        assert response.status_code == 400

    async def test_rejects_a_duplicate(self, client, workspace_with_member, rostered_student):
        response = await client.post(
            f"/api/workspaces/{workspace_with_member['id']}/students",
            json={"tutorStudentId": rostered_student},
        )

        assert response.status_code == 409

    async def test_removes_a_member_once_and_adds_them_again(
        self, client, workspace_with_member, rostered_student
    ):
        path = f"/api/workspaces/{workspace_with_member['id']}/students"

        removed = await client.delete(f"{path}/{rostered_student}")
        listed_after_removal = (await client.get(path)).json()
        removed_again = await client.delete(f"{path}/{rostered_student}")
        added_again = await client.post(path, json={"tutorStudentId": rostered_student})

        assert (removed.status_code, listed_after_removal) == (204, [])
        assert (removed_again.status_code, added_again.status_code) == (404, 201)
        listed = (await client.get(path)).json()
        assert [member["tutorStudentId"] for member in listed] == [rostered_student]


class TestMaterials:
    async def test_attaches_and_lists_the_material(self, client, workspace, material):
        path = f"/api/workspaces/{workspace['id']}/materials"

        response = await client.post(path, json={"materialId": material["id"]})

        assert response.status_code == 201
        body = response.json()
        assert body == {
            "id": material["id"],
            "title": "Present perfect",
            "description": "Bring the workbook",
            "fileName": "present-perfect.pdf",
            "mimeType": "application/pdf",
            "fileSizeBytes": 24_576,
            "categoryId": None,
            "createdAt": material["createdAt"],
            "attachedAt": ANY,
        }
        assert body["attachedAt"].endswith("Z")
        listed = (await client.get(path)).json()
        assert (listed["totalElements"], listed["content"]) == (1, [body])

    async def test_pages_from_the_material_attached_last(self, client, workspace_with_material):
        path = f"/api/workspaces/{workspace_with_material['id']}/materials"
        first = (await client.get(path)).json()["content"][0]["id"]
        created = await client.post(
            "/api/materials",
            json={
                "title": "Past simple",
                "fileName": "past-simple.pdf",
                "mimeType": "application/pdf",
                "fileSizeBytes": 24_576,
            },
        )
        await client.post(path, json={"materialId": created.json()["material"]["id"]})

        body = (await client.get(path, params={"page": 1, "size": 1})).json()

        assert [item["id"] for item in body.pop("content")] == [first]
        assert body == {"page": 1, "size": 1, "totalElements": 2, "totalPages": 2}

    async def test_answers_404_for_an_unknown_material(self, client, workspace):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/materials", json={"materialId": str(uuid4())}
        )

        assert response.status_code == 404

    async def test_rejects_an_archived_workspace(self, client, workspace, material):
        await client.patch(f"/api/workspaces/{workspace['id']}/archive")

        response = await client.post(
            f"/api/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
        )

        assert response.status_code == 409

    async def test_rejects_a_duplicate(self, client, workspace_with_material, material):
        response = await client.post(
            f"/api/workspaces/{workspace_with_material['id']}/materials",
            json={"materialId": material["id"]},
        )

        assert response.status_code == 409

    async def test_detaches_quietly_and_leaves_the_material_in_the_library(
        self, client, workspace_with_material, material
    ):
        path = f"/api/workspaces/{workspace_with_material['id']}/materials"

        detached = await client.delete(f"{path}/{material['id']}")
        detached_again = await client.delete(f"{path}/{material['id']}")

        assert (detached.status_code, detached_again.status_code) == (204, 204)
        assert (await client.get(path)).json()["content"] == []
        assert (await client.get(f"/api/materials/{material['id']}")).status_code == 200
