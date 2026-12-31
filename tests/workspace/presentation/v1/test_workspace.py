from unittest.mock import ANY
from uuid import uuid4

import pytest

from ..conftest import outcomes


def routes(workspace_id, tutor_student_id, material_id) -> list[tuple[str, str, dict | None]]:
    base = f"/api/v1/workspaces/{workspace_id}"
    return [
        ("GET", base, None),
        ("PATCH", base, {"name": "Physics"}),
        ("GET", f"{base}/upcoming-lessons", None),
        ("PATCH", f"{base}/archive", None),
        ("PATCH", f"{base}/activate", None),
        ("POST", f"{base}/students", {"tutorStudentId": tutor_student_id}),
        ("GET", f"{base}/students", None),
        ("DELETE", f"{base}/students/{tutor_student_id}", None),
        ("POST", f"{base}/materials", {"materialId": material_id}),
        ("GET", f"{base}/materials", None),
        ("GET", f"{base}/materials/{material_id}/download-url", None),
        ("DELETE", f"{base}/materials/{material_id}", None),
    ]


async def answers(client, table, expected: int) -> tuple[dict[str, int], dict[str, int]]:
    actual = {
        f"{method} {path}": (await client.request(method, path, json=body)).status_code
        for method, path, body in table
    }
    return actual, dict.fromkeys(actual, expected)


class TestAccess:
    # GIVEN a class of one tutor with a student and a material
    # WHEN another tutor calls every route with its id and with an unknown one
    # THEN the API answers 404 each time, and the class does not change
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
        await client.post("/api/v1/auth/register", json=eve | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/v1/auth/login", json=eve)
        foreign = routes(workspace_id, rostered_student, material["id"])
        actual, expected = await answers(client, foreign, 404)
        assert actual == expected

        await client.post("/api/v1/auth/login", json=signed_in)
        stored = (await client.get(f"/api/v1/workspaces/{workspace_id}")).json()["data"]
        members = (await client.get(f"/api/v1/workspaces/{workspace_id}/students")).json()["data"]
        materials = (await client.get(f"/api/v1/workspaces/{workspace_id}/materials")).json()[
            "data"
        ]
        assert (stored["name"], stored["status"]) == ("Math", "ACTIVE")
        assert [member["tutorStudentId"] for member in members] == [rostered_student]
        assert [item["id"] for item in materials["content"]] == [material["id"]]

    # GIVEN a class of one tutor
    # WHEN another tutor calls every route with its id and with an unknown one
    # THEN the answers are the same 404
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

    # GIVEN a class the student never joined, a class the student has left and an unknown id
    # WHEN the student opens each of them
    # THEN the answers are the same 404
    async def test_a_student_reads_a_workspace_out_of_reach_exactly_like_a_missing_one(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        created = await client.post("/api/v1/workspaces", json={"name": "Physics"})
        never_joined = created.json()["data"]["id"]
        left = workspace_with_member["id"]
        await client.delete(f"/api/v1/workspaces/{left}/students/{rostered_student}")
        await client.post("/api/v1/auth/login", json=student_credentials)

        for hidden in (never_joined, left, str(uuid4())):
            table = [("GET", f"/api/v1/workspaces/{hidden}", None)]
            assert await outcomes(client, table, hidden) == {
                "GET /api/v1/workspaces/<id>": (404, "Workspace not found: <id>")
            }

    # GIVEN a student and a material of another tutor
    # WHEN the tutor adds them to the own class or removes them, and does the same with unknown ids
    # THEN the answers are the same for a foreign id and for an unknown one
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
                "/api/v1/materials",
                json={
                    "title": "Present perfect",
                    "fileName": "present-perfect.pdf",
                    "mimeType": "application/pdf",
                    "fileSizeBytes": 24_576,
                },
                headers=other_tutor,
            )
        ).json()["data"]["material"]["id"]
        await client.post("/api/v1/auth/login", json=signed_in)
        students = f"/api/v1/workspaces/{workspace['id']}/students"
        materials = f"/api/v1/workspaces/{workspace['id']}/materials"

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

    # GIVEN a signed-in student
    # WHEN the student calls every route that only a tutor may use
    # THEN the API answers 403 each time
    async def test_refuses_a_student_on_every_route(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)
        material_id = str(uuid4())
        base = f"/api/v1/workspaces/{workspace['id']}"
        readable = {
            ("GET", base),
            ("GET", f"{base}/materials"),
            ("GET", f"{base}/materials/{material_id}/download-url"),
        }
        table = [
            ("POST", "/api/v1/workspaces", {"name": "Math"}),
            *(
                route
                for route in routes(workspace["id"], str(uuid4()), material_id)
                if route[:2] not in readable
            ),
            ("GET", "/api/v1/materials", None),
            ("GET", f"/api/v1/materials/{material_id}", None),
            ("GET", f"/api/v1/materials/{material_id}/download-url", None),
        ]

        actual, expected = await answers(client, table, 403)
        assert actual == expected


class TestCreateWorkspace:
    # GIVEN a signed-in tutor
    # WHEN the tutor creates a class with a description and a price
    # THEN the API returns the active class with every field
    async def test_creates_the_workspace_with_every_field(self, client, signed_in):
        response = await client.post(
            "/api/v1/workspaces",
            json={
                "name": "Math",
                "description": "Evening group",
                "lessonPrice": "150.00",
                "currency": "PLN",
            },
        )

        assert response.status_code == 201
        body = response.json()["data"]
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

    # GIVEN a blank name, a price without a currency or with a code that is not a currency
    # WHEN the tutor creates a class with it
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "body",
        [
            {"name": "   "},
            {"name": "Math", "lessonPrice": "150.00"},
            {"name": "Math", "lessonPrice": "150.00", "currency": "XYZ"},
        ],
        ids=["blank-name", "price-without-currency", "unknown-currency"],
    )
    async def test_rejects_an_invalid_body(self, client, signed_in, body):
        assert (await client.post("/api/v1/workspaces", json=body)).status_code == 400


class TestGetWorkspaces:
    # GIVEN a tutor with a class
    # WHEN the tutor lists the classes
    # THEN the page has a short form of the class without the price
    async def test_returns_a_page_of_summaries(self, client, workspace):
        response = await client.get("/api/v1/workspaces")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["totalElements"] == 1
        assert body["content"] == [
            {"id": workspace["id"], "name": "Math", "description": None, "status": "ACTIVE"}
        ]

    # GIVEN a tutor with an older and a newer class
    # WHEN the tutor opens the second page of one item
    # THEN it has the older class and the right totals
    async def test_pages_from_the_newest_workspace(self, client, workspace):
        await client.post("/api/v1/workspaces", json={"name": "Physics"})

        body = (await client.get("/api/v1/workspaces", params={"page": 1, "size": 1})).json()[
            "data"
        ]

        assert [item["id"] for item in body.pop("content")] == [workspace["id"]]
        assert body == {"page": 1, "size": 1, "totalElements": 2, "totalPages": 2}

    # GIVEN a tutor with an active class
    # WHEN the classes are listed by status in different letter cases
    # THEN each spelling of "active" finds the class, and "archived" finds nothing
    async def test_filters_by_status_in_any_casing(self, client, workspace):
        pages = [
            await client.get("/api/v1/workspaces", params={"status": value})
            for value in ("ACTIVE", "active", "Active", "ARCHIVED")
        ]
        totals = [page.json()["data"]["totalElements"] for page in pages]

        assert totals == [1, 1, 1, 0]

    # GIVEN a status that does not exist
    # WHEN the tutor lists the classes by it
    # THEN the API answers 400
    async def test_rejects_an_unknown_status(self, client, signed_in):
        assert (
            await client.get("/api/v1/workspaces", params={"status": "GONE"})
        ).status_code == 400

    # GIVEN a student who is in a class with a price
    # WHEN the student lists the classes
    # THEN the class is returned without the price
    async def test_lists_a_member_student_their_workspace_without_a_price(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get("/api/v1/workspaces")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["totalElements"] == 1
        assert body["content"][0] == {
            "id": workspace_with_member["id"],
            "name": "Math",
            "description": None,
            "status": "ACTIVE",
        }

    # GIVEN a student who is in no class
    # WHEN the student lists the classes
    # THEN the page is empty
    async def test_answers_an_empty_page_to_a_student_outside_every_workspace(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get("/api/v1/workspaces")

        assert response.status_code == 200
        assert response.json()["data"]["totalElements"] == 0

    # GIVEN a student who is in an archived class
    # WHEN the student lists the classes by status
    # THEN the class is found as archived and not as active
    async def test_filters_a_students_workspaces_by_status(
        self, client, workspace_with_member, student_credentials
    ):
        await client.patch(f"/api/v1/workspaces/{workspace_with_member['id']}/archive")
        await client.post("/api/v1/auth/login", json=student_credentials)

        archived = await client.get("/api/v1/workspaces", params={"status": "ARCHIVED"})
        active = await client.get("/api/v1/workspaces", params={"status": "ACTIVE"})

        archived_ids = [item["id"] for item in archived.json()["data"]["content"]]
        assert archived_ids == [workspace_with_member["id"]]
        assert active.json()["data"]["totalElements"] == 0

    # GIVEN a student whom the tutor has archived
    # WHEN the student lists the classes
    # THEN the page is empty
    async def test_hides_the_workspaces_of_a_tutor_who_archived_the_student(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        await client.patch(f"/api/v1/students/{rostered_student}/archive")
        await client.post("/api/v1/auth/login", json=student_credentials)

        assert (await client.get("/api/v1/workspaces")).json()["data"]["totalElements"] == 0


class TestGetWorkspace:
    # GIVEN a tutor with a class
    # WHEN the tutor opens it
    # THEN the API returns the same values as when it was created
    async def test_returns_the_workspace(self, client, workspace):
        response = await client.get(f"/api/v1/workspaces/{workspace['id']}")

        assert response.status_code == 200
        assert response.json()["data"] == workspace

    # GIVEN a tutor with a class
    # WHEN the tutor opens it
    # THEN the answer has the price and no list of members
    async def test_keeps_the_full_workspace_for_its_tutor(self, client, workspace):
        body = (await client.get(f"/api/v1/workspaces/{workspace['id']}")).json()["data"]

        assert {"tutorId", "lessonPrice", "currency"} <= set(body)
        assert "members" not in body

    # GIVEN a student who is in a class
    # WHEN the student opens it
    # THEN the answer has the tutor and the members, but not the price
    async def test_shows_a_member_student_the_tutor_and_members_without_a_price(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(f"/api/v1/workspaces/{workspace_with_member['id']}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert set(body) == {"id", "name", "description", "status", "tutor", "members"}
        assert body["tutor"]["fullName"] == "Ada Lovelace"
        assert set(body["tutor"]) == {"id", "fullName"}
        assert body["members"] == [{"fullName": "John Doe", "email": "john@lumen.io"}]

    # GIVEN a student who is in an archived class
    # WHEN the student opens it
    # THEN the API returns it as archived
    async def test_lets_a_member_open_an_archived_workspace(
        self, client, workspace_with_member, student_credentials
    ):
        await client.patch(f"/api/v1/workspaces/{workspace_with_member['id']}/archive")
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(f"/api/v1/workspaces/{workspace_with_member['id']}")

        assert response.status_code == 200
        assert response.json()["data"]["status"] == "ARCHIVED"

    # GIVEN a class that the student is not in
    # WHEN the student opens it
    # THEN the API answers 404
    async def test_answers_404_to_a_student_outside_the_workspace(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)

        assert (await client.get(f"/api/v1/workspaces/{workspace['id']}")).status_code == 404

    # GIVEN a student who was removed from a class
    # WHEN the student opens it
    # THEN the API answers 404
    async def test_answers_404_to_a_member_removed_from_the_workspace(
        self, client, workspace_with_member, rostered_student, student_credentials
    ):
        await client.delete(
            f"/api/v1/workspaces/{workspace_with_member['id']}/students/{rostered_student}"
        )
        await client.post("/api/v1/auth/login", json=student_credentials)

        assert (
            await client.get(f"/api/v1/workspaces/{workspace_with_member['id']}")
        ).status_code == 404

    # GIVEN a student who is in a class
    # WHEN the student opens the list of members that the tutor uses
    # THEN the API answers 403
    async def test_keeps_the_member_roster_tutor_only(
        self, client, workspace_with_member, student_credentials
    ):
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(f"/api/v1/workspaces/{workspace_with_member['id']}/students")

        assert response.status_code == 403


class TestUpdateWorkspace:
    # GIVEN a workspace with a description and a price
    # WHEN the tutor sends some of the fields, with a value, empty or as null
    # THEN these fields are written or cleared, and the others keep their value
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
        path = f"/api/v1/workspaces/{workspace['id']}"
        await client.patch(
            path, json={"description": "Evening group", "lessonPrice": "200.00", "currency": "PLN"}
        )

        response = await client.patch(path, json=payload)

        assert response.status_code == 200
        body = response.json()["data"]
        assert body == (await client.get(path)).json()["data"]
        assert (
            body["name"],
            body["description"],
            body["lessonPrice"],
            body["currency"],
        ) == expected

    # GIVEN a workspace of the tutor
    # WHEN the tutor sends the price or the currency without the other, with a value or as null
    # THEN the API answers 400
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
        response = await client.patch(f"/api/v1/workspaces/{workspace['id']}", json=payload)

        assert response.status_code == 400

    # GIVEN a workspace of the tutor
    # WHEN the tutor sends its name as null
    # THEN the API answers 400
    async def test_rejects_a_name_sent_as_null(self, client, workspace):
        response = await client.patch(f"/api/v1/workspaces/{workspace['id']}", json={"name": None})

        assert response.status_code == 400


class TestArchiveAndActivate:
    # GIVEN an active class
    # WHEN the tutor archives it twice and then activates it twice
    # THEN the first change works each time, and the repeated one is answered with 409
    async def test_archives_and_reactivates_the_workspace(self, client, workspace):
        path = f"/api/v1/workspaces/{workspace['id']}"

        archived = await client.patch(f"{path}/archive")
        archived_again = await client.patch(f"{path}/archive")
        status_after_archive = (await client.get(path)).json()["data"]["status"]
        activated = await client.patch(f"{path}/activate")
        activated_again = await client.patch(f"{path}/activate")
        status_after_activate = (await client.get(path)).json()["data"]["status"]

        assert [
            archived.status_code,
            archived_again.status_code,
            status_after_archive,
            activated.status_code,
            activated_again.status_code,
            status_after_activate,
        ] == [204, 409, "ARCHIVED", 204, 409, "ACTIVE"]


class TestMembers:
    # GIVEN a class and a student of the tutor
    # WHEN the tutor adds the student to the class
    # THEN the API returns the student, and the list of members has the same entry
    async def test_adds_and_lists_a_rostered_student(
        self, client, workspace, rostered_student, student_account
    ):
        path = f"/api/v1/workspaces/{workspace['id']}/students"

        response = await client.post(path, json={"tutorStudentId": rostered_student})

        assert response.status_code == 201
        body = response.json()["data"]
        assert body == {
            "id": ANY,
            "tutorStudentId": rostered_student,
            "studentId": student_account,
            "fullName": "John Doe",
            "email": "john@lumen.io",
            "addedAt": ANY,
        }
        assert body["addedAt"].endswith("Z")
        assert (await client.get(path)).json()["data"] == [body]

    # GIVEN a class of the tutor
    # WHEN the tutor adds an unknown student to it
    # THEN the API answers 404
    async def test_answers_404_for_an_unknown_roster_entry(self, client, workspace):
        response = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/students", json={"tutorStudentId": str(uuid4())}
        )

        assert response.status_code == 404

    # GIVEN an archived student
    # WHEN the tutor adds the student to a class
    # THEN the API answers 400
    async def test_rejects_an_archived_roster_entry(self, client, workspace, rostered_student):
        await client.patch(f"/api/v1/students/{rostered_student}/archive")

        response = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": rostered_student},
        )

        assert response.status_code == 400

    # GIVEN a student who is already in the class
    # WHEN the tutor adds the student again
    # THEN the API answers 409
    async def test_rejects_a_duplicate(self, client, workspace_with_member, rostered_student):
        response = await client.post(
            f"/api/v1/workspaces/{workspace_with_member['id']}/students",
            json={"tutorStudentId": rostered_student},
        )

        assert response.status_code == 409

    # GIVEN a student who is in a class
    # WHEN the tutor removes the student twice and then adds the student again
    # THEN the second removal is answered with 404, and the student is in the class again
    async def test_removes_a_member_once_and_adds_them_again(
        self, client, workspace_with_member, rostered_student
    ):
        path = f"/api/v1/workspaces/{workspace_with_member['id']}/students"

        removed = await client.delete(f"{path}/{rostered_student}")
        listed_after_removal = (await client.get(path)).json()["data"]
        removed_again = await client.delete(f"{path}/{rostered_student}")
        added_again = await client.post(path, json={"tutorStudentId": rostered_student})

        assert (removed.status_code, listed_after_removal) == (204, [])
        assert (removed_again.status_code, added_again.status_code) == (404, 201)
        listed = (await client.get(path)).json()["data"]
        assert [member["tutorStudentId"] for member in listed] == [rostered_student]


class TestMaterials:
    # GIVEN a class and a material of the tutor
    # WHEN the tutor attaches the material to the class
    # THEN the API returns the material, and the list of the class has the same entry
    async def test_attaches_and_lists_the_material(self, client, workspace, material):
        path = f"/api/v1/workspaces/{workspace['id']}/materials"

        response = await client.post(path, json={"materialId": material["id"]})

        assert response.status_code == 201
        body = response.json()["data"]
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
        listed = (await client.get(path)).json()["data"]
        assert (listed["totalElements"], listed["content"]) == (1, [body])

    # GIVEN a class with two materials attached one after another
    # WHEN the tutor opens the second page of one item
    # THEN it has the material attached first and the right totals
    async def test_pages_from_the_material_attached_last(self, client, workspace_with_material):
        path = f"/api/v1/workspaces/{workspace_with_material['id']}/materials"
        first = (await client.get(path)).json()["data"]["content"][0]["id"]
        created = await client.post(
            "/api/v1/materials",
            json={
                "title": "Past simple",
                "fileName": "past-simple.pdf",
                "mimeType": "application/pdf",
                "fileSizeBytes": 24_576,
            },
        )
        await client.post(path, json={"materialId": created.json()["data"]["material"]["id"]})

        body = (await client.get(path, params={"page": 1, "size": 1})).json()["data"]

        assert [item["id"] for item in body.pop("content")] == [first]
        assert body == {"page": 1, "size": 1, "totalElements": 2, "totalPages": 2}

    # GIVEN a class of the tutor
    # WHEN the tutor attaches an unknown material to it
    # THEN the API answers 404
    async def test_answers_404_for_an_unknown_material(self, client, workspace):
        response = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/materials", json={"materialId": str(uuid4())}
        )

        assert response.status_code == 404

    # GIVEN an archived class
    # WHEN the tutor attaches a material to it
    # THEN the API answers 409
    async def test_rejects_an_archived_workspace(self, client, workspace, material):
        await client.patch(f"/api/v1/workspaces/{workspace['id']}/archive")

        response = await client.post(
            f"/api/v1/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
        )

        assert response.status_code == 409

    # GIVEN a material that is already attached to the class
    # WHEN the tutor attaches it again
    # THEN the API answers 409
    async def test_rejects_a_duplicate(self, client, workspace_with_material, material):
        response = await client.post(
            f"/api/v1/workspaces/{workspace_with_material['id']}/materials",
            json={"materialId": material["id"]},
        )

        assert response.status_code == 409

    # GIVEN a class with an attached material
    # WHEN the tutor detaches it twice
    # THEN the API answers 204 both times, and the material stays in the library
    async def test_detaches_quietly_and_leaves_the_material_in_the_library(
        self, client, workspace_with_material, material
    ):
        path = f"/api/v1/workspaces/{workspace_with_material['id']}/materials"

        detached = await client.delete(f"{path}/{material['id']}")
        detached_again = await client.delete(f"{path}/{material['id']}")

        assert (detached.status_code, detached_again.status_code) == (204, 204)
        assert (await client.get(path)).json()["data"]["content"] == []
        assert (await client.get(f"/api/v1/materials/{material['id']}")).status_code == 200


class TestStudentMaterials:
    @pytest.fixture
    async def shared(self, client, workspace_with_member, workspace_with_material, material):
        category = await client.post("/api/v1/material-categories", json={"name": "Grammar"})
        await client.patch(
            f"/api/v1/materials/{material['id']}",
            json={"categoryId": category.json()["data"]["id"]},
        )
        return f"/api/v1/workspaces/{workspace_with_member['id']}/materials"

    # GIVEN a material in a category of the tutor, attached to a class with a student
    # WHEN the tutor and then the student open the materials of the class
    # THEN both see the same material, and only the student sees it without the category
    async def test_shows_a_member_the_materials_without_a_category(
        self, client, shared, material, student_credentials
    ):
        for_tutor = (await client.get(shared)).json()["data"]
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(shared)

        assert response.status_code == 200
        body = response.json()["data"]
        assert for_tutor["content"][0]["categoryId"] is not None
        assert body["content"] == [for_tutor["content"][0] | {"categoryId": None}]
        assert body["totalElements"] == 1

    # GIVEN a material attached to a class with a student
    # WHEN the tutor and then the student ask for its download link
    # THEN both get a signed link to the file, and the object key is not in the answer
    async def test_gives_the_tutor_and_a_member_a_download_link(
        self, client, shared, material, student_credentials
    ):
        path = f"{shared}/{material['id']}/download-url"
        for_tutor = await client.get(path)
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(path)

        assert (for_tutor.status_code, response.status_code) == (200, 200)
        body = response.json()["data"]
        assert set(body) == {"url"}
        assert body["url"].startswith("https://storage.test/")
        assert body["url"].endswith("?signature=download")

    # GIVEN a class with a student and a material of the tutor that is not attached to it
    # WHEN the student asks for the download link of that material and of an unknown id
    # THEN the answers are the same 404
    async def test_hides_a_material_not_attached_to_the_workspace(
        self, client, shared, student_credentials
    ):
        created = await client.post(
            "/api/v1/materials",
            json={
                "title": "Past simple",
                "fileName": "past-simple.pdf",
                "mimeType": "application/pdf",
                "fileSizeBytes": 24_576,
            },
        )
        not_attached = created.json()["data"]["material"]["id"]
        await client.post("/api/v1/auth/login", json=student_credentials)

        for hidden in (not_attached, str(uuid4())):
            table = [("GET", f"{shared}/{hidden}/download-url", None)]
            assert await outcomes(client, table, hidden) == {
                f"GET {shared}/<id>/download-url": (404, "WorkspaceMaterial not found: <id>")
            }

    # GIVEN a material that the tutor detached from a class with a student
    # WHEN the student asks for its download link
    # THEN the API answers 404
    async def test_stops_signing_a_detached_material(
        self, client, shared, material, student_credentials
    ):
        await client.delete(f"{shared}/{material['id']}")
        await client.post("/api/v1/auth/login", json=student_credentials)

        response = await client.get(f"{shared}/{material['id']}/download-url")

        assert response.status_code == 404

    # GIVEN a class with a material that the student never joined or has left
    # WHEN the student opens its materials and asks for the download link
    # THEN the class is not found on both routes
    @pytest.mark.parametrize("out_of_reach", ["never_joined", "left"])
    async def test_hides_a_workspace_out_of_reach(
        self,
        client,
        shared,
        workspace_with_member,
        rostered_student,
        material,
        student_credentials,
        out_of_reach,
    ):
        workspace_id = workspace_with_member["id"]
        if out_of_reach == "never_joined":
            created = await client.post("/api/v1/workspaces", json={"name": "Physics"})
            workspace_id = created.json()["data"]["id"]
            await client.post(
                f"/api/v1/workspaces/{workspace_id}/materials",
                json={"materialId": material["id"]},
            )
        if out_of_reach == "left":
            await client.delete(f"/api/v1/workspaces/{workspace_id}/students/{rostered_student}")
        await client.post("/api/v1/auth/login", json=student_credentials)
        materials = f"/api/v1/workspaces/{workspace_id}/materials"
        table = [
            ("GET", materials, None),
            ("GET", f"{materials}/{material['id']}/download-url", None),
        ]

        assert set((await outcomes(client, table, workspace_id)).values()) == {
            (404, "Workspace not found: <id>")
        }

    # GIVEN an archived class with a material that the student is in
    # WHEN the student opens the materials and asks for the download link
    # THEN the student still gets both
    async def test_keeps_an_archived_workspace_for_a_member(
        self, client, shared, material, student_credentials
    ):
        await client.patch(shared.removesuffix("/materials") + "/archive")
        await client.post("/api/v1/auth/login", json=student_credentials)

        listed = await client.get(shared)
        link = await client.get(f"{shared}/{material['id']}/download-url")

        assert (listed.status_code, link.status_code) == (200, 200)
        assert [item["id"] for item in listed.json()["data"]["content"]] == [material["id"]]

    # GIVEN an archived class with a material
    # WHEN its tutor opens the materials and asks for the download link
    # THEN the tutor still gets both
    async def test_keeps_an_archived_workspace_for_its_tutor(self, client, shared, material):
        await client.patch(shared.removesuffix("/materials") + "/archive")

        listed = await client.get(shared)
        link = await client.get(f"{shared}/{material['id']}/download-url")

        assert (listed.status_code, link.status_code) == (200, 200)
        assert [item["id"] for item in listed.json()["data"]["content"]] == [material["id"]]
