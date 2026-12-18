from uuid import uuid4

import pytest


class TestCreateWorkspace:
    async def test_creates_the_workspace(self, client, signed_in):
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
        assert body["name"] == "Math"
        assert body["description"] == "Evening group"
        assert body["lessonPrice"] == "150.00"
        assert body["currency"] == "PLN"
        assert body["status"] == "ACTIVE"

    async def test_leaves_the_optional_fields_empty(self, client, signed_in):
        body = (await client.post("/api/workspaces", json={"name": "Math"})).json()

        assert body["description"] is None
        assert body["lessonPrice"] is None
        assert body["currency"] is None

    async def test_rejects_a_price_without_a_currency(self, client, signed_in):
        response = await client.post(
            "/api/workspaces", json={"name": "Math", "lessonPrice": "150.00"}
        )

        assert response.status_code == 400

    async def test_rejects_a_currency_without_a_price(self, client, signed_in):
        response = await client.post("/api/workspaces", json={"name": "Math", "currency": "PLN"})

        assert response.status_code == 400

    async def test_serialises_the_timestamps_as_utc(self, client, workspace):
        assert workspace["createdAt"].endswith("Z")
        assert workspace["updatedAt"].endswith("Z")

    @pytest.mark.parametrize("name", ["", "   ", "x" * 256])
    async def test_rejects_an_unusable_name(self, client, signed_in, name):
        assert (await client.post("/api/workspaces", json={"name": name})).status_code == 400

    async def test_rejects_an_anonymous_caller(self, client, app):
        assert (await client.post("/api/workspaces", json={"name": "Math"})).status_code == 401

    async def test_rejects_a_student_caller(self, client, student_account, student_credentials):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.post("/api/workspaces", json={"name": "Math"})

        assert response.status_code == 403


class TestGetWorkspaces:
    async def test_returns_a_page_of_summaries(self, client, workspace):
        response = await client.get("/api/workspaces")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        assert body["content"][0] == {
            "id": workspace["id"],
            "name": "Math",
            "description": None,
            "status": "ACTIVE",
        }

    async def test_returns_an_empty_page_for_a_fresh_tutor(self, client, signed_in):
        assert (await client.get("/api/workspaces")).json()["content"] == []

    @pytest.mark.parametrize("value", ["ACTIVE", "active", "Active"])
    async def test_accepts_any_casing_on_the_status_filter(self, client, workspace, value):
        response = await client.get("/api/workspaces", params={"status": value})

        assert response.json()["totalElements"] == 1

    async def test_filters_out_the_other_status(self, client, workspace):
        body = (await client.get("/api/workspaces", params={"status": "ARCHIVED"})).json()

        assert body["totalElements"] == 0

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
        assert response.json()["id"] == workspace["id"]

    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in):
        assert (await client.get(f"/api/workspaces/{uuid4()}")).status_code == 404

    async def test_answers_404_for_another_tutors_workspace(self, client, workspace):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
        await client.post("/api/auth/login", json=other)

        assert (await client.get(f"/api/workspaces/{workspace['id']}")).status_code == 404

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
    async def test_writes_the_fields_given(self, client, workspace):
        response = await client.patch(
            f"/api/workspaces/{workspace['id']}",
            json={"name": "Physics", "lessonPrice": "200.00", "currency": "PLN"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["name"] == "Physics"
        assert body["lessonPrice"] == "200.00"

    async def test_keeps_the_fields_left_out(self, client, workspace):
        await client.patch(
            f"/api/workspaces/{workspace['id']}",
            json={"description": "Evening group", "lessonPrice": "200.00", "currency": "PLN"},
        )

        body = (await client.patch(f"/api/workspaces/{workspace['id']}", json={})).json()

        assert body["name"] == "Math"
        assert body["description"] == "Evening group"
        assert body["lessonPrice"] == "200.00"

    async def test_rejects_a_blank_name(self, client, workspace):
        response = await client.patch(f"/api/workspaces/{workspace['id']}", json={"name": "  "})

        assert response.status_code == 400

    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in):
        assert (await client.patch(f"/api/workspaces/{uuid4()}", json={})).status_code == 404


class TestArchiveAndActivate:
    async def test_archives_the_workspace(self, client, workspace):
        response = await client.patch(f"/api/workspaces/{workspace['id']}/archive")

        assert response.status_code == 204
        body = (await client.get(f"/api/workspaces/{workspace['id']}")).json()
        assert body["status"] == "ARCHIVED"

    async def test_rejects_archiving_twice(self, client, workspace):
        await client.patch(f"/api/workspaces/{workspace['id']}/archive")

        assert (await client.patch(f"/api/workspaces/{workspace['id']}/archive")).status_code == 409

    async def test_activates_an_archived_workspace(self, client, workspace):
        await client.patch(f"/api/workspaces/{workspace['id']}/archive")

        response = await client.patch(f"/api/workspaces/{workspace['id']}/activate")

        assert response.status_code == 204
        body = (await client.get(f"/api/workspaces/{workspace['id']}")).json()
        assert body["status"] == "ACTIVE"

    async def test_rejects_activating_an_active_workspace(self, client, workspace):
        assert (
            await client.patch(f"/api/workspaces/{workspace['id']}/activate")
        ).status_code == 409


class TestAddMember:
    async def test_adds_a_rostered_student(
        self, client, workspace, rostered_student, student_account
    ):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": rostered_student},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["tutorStudentId"] == rostered_student
        assert body["studentId"] == student_account
        assert body["fullName"] == "John Doe"
        assert body["email"] == "john@lumen.io"
        assert body["addedAt"].endswith("Z")

    async def test_answers_404_for_an_unknown_roster_entry(self, client, workspace):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/students", json={"tutorStudentId": str(uuid4())}
        )

        assert response.status_code == 404

    async def test_adds_again_a_student_who_was_removed(
        self, client, workspace_with_member, rostered_student
    ):
        path = f"/api/workspaces/{workspace_with_member['id']}/students"
        await client.delete(f"{path}/{rostered_student}")

        response = await client.post(path, json={"tutorStudentId": rostered_student})

        assert response.status_code == 201
        listed = (await client.get(path)).json()
        assert [member["tutorStudentId"] for member in listed] == [rostered_student]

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

    async def test_answers_404_for_an_unknown_workspace(self, client, rostered_student):
        response = await client.post(
            f"/api/workspaces/{uuid4()}/students", json={"tutorStudentId": rostered_student}
        )

        assert response.status_code == 404

    async def test_rejects_a_body_without_a_student(self, client, workspace):
        response = await client.post(f"/api/workspaces/{workspace['id']}/students", json={})

        assert response.status_code == 400


class TestGetMembers:
    async def test_lists_the_members(self, client, workspace_with_member, rostered_student):
        response = await client.get(f"/api/workspaces/{workspace_with_member['id']}/students")

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 1
        assert body[0]["tutorStudentId"] == rostered_student

    async def test_returns_an_empty_list_for_an_empty_workspace(self, client, workspace):
        response = await client.get(f"/api/workspaces/{workspace['id']}/students")

        assert response.json() == []

    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in):
        assert (await client.get(f"/api/workspaces/{uuid4()}/students")).status_code == 404


class TestRemoveMember:
    async def test_removes_the_member(self, client, workspace_with_member, rostered_student):
        response = await client.delete(
            f"/api/workspaces/{workspace_with_member['id']}/students/{rostered_student}"
        )

        assert response.status_code == 204
        listed = await client.get(f"/api/workspaces/{workspace_with_member['id']}/students")
        assert listed.json() == []

    async def test_answers_404_for_a_student_who_was_never_a_member(
        self, client, workspace, rostered_student
    ):
        response = await client.delete(
            f"/api/workspaces/{workspace['id']}/students/{rostered_student}"
        )

        assert response.status_code == 404

    async def test_answers_404_when_removing_twice(
        self, client, workspace_with_member, rostered_student
    ):
        path = f"/api/workspaces/{workspace_with_member['id']}/students/{rostered_student}"
        await client.delete(path)

        response = await client.delete(path)

        assert response.status_code == 404

    async def test_answers_404_for_an_unknown_workspace(self, client, rostered_student):
        response = await client.delete(f"/api/workspaces/{uuid4()}/students/{rostered_student}")

        assert response.status_code == 404


class TestAttachMaterial:
    async def test_attaches_the_material(self, client, workspace, material):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
        )

        assert response.status_code == 201
        body = response.json()
        assert body["id"] == material["id"]
        assert body["title"] == "Present perfect"
        assert body["description"] == "Bring the workbook"
        assert body["fileName"] == "present-perfect.pdf"
        assert body["mimeType"] == "application/pdf"
        assert body["fileSizeBytes"] == 24_576
        assert body["categoryId"] is None
        assert body["attachedAt"].endswith("Z")

    async def test_answers_404_for_an_unknown_material(self, client, workspace):
        response = await client.post(
            f"/api/workspaces/{workspace['id']}/materials", json={"materialId": str(uuid4())}
        )

        assert response.status_code == 404

    async def test_answers_404_for_an_unknown_workspace(self, client, material):
        response = await client.post(
            f"/api/workspaces/{uuid4()}/materials", json={"materialId": material["id"]}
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

    async def test_rejects_a_body_without_a_material(self, client, workspace):
        response = await client.post(f"/api/workspaces/{workspace['id']}/materials", json={})

        assert response.status_code == 400

    async def test_rejects_a_student_caller(
        self, client, workspace, material, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.post(
            f"/api/workspaces/{workspace['id']}/materials", json={"materialId": material["id"]}
        )

        assert response.status_code == 403


class TestGetWorkspaceMaterials:
    async def test_lists_the_attached_materials(self, client, workspace_with_material, material):
        response = await client.get(f"/api/workspaces/{workspace_with_material['id']}/materials")

        assert response.status_code == 200
        body = response.json()
        assert body["totalElements"] == 1
        assert body["content"][0]["id"] == material["id"]
        assert body["content"][0]["attachedAt"].endswith("Z")

    async def test_returns_an_empty_page_for_a_workspace_without_materials(self, client, workspace):
        body = (await client.get(f"/api/workspaces/{workspace['id']}/materials")).json()

        assert body["content"] == []
        assert body["totalElements"] == 0

    async def test_answers_404_for_an_unknown_workspace(self, client, signed_in):
        assert (await client.get(f"/api/workspaces/{uuid4()}/materials")).status_code == 404

    async def test_rejects_a_student_caller(
        self, client, workspace, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.get(f"/api/workspaces/{workspace['id']}/materials")

        assert response.status_code == 403


class TestDetachMaterial:
    async def test_detaches_the_material(self, client, workspace_with_material, material):
        response = await client.delete(
            f"/api/workspaces/{workspace_with_material['id']}/materials/{material['id']}"
        )

        assert response.status_code == 204
        listed = await client.get(f"/api/workspaces/{workspace_with_material['id']}/materials")
        assert listed.json()["content"] == []

    async def test_leaves_the_material_in_the_library(
        self, client, workspace_with_material, material
    ):
        await client.delete(
            f"/api/workspaces/{workspace_with_material['id']}/materials/{material['id']}"
        )

        assert (await client.get(f"/api/materials/{material['id']}")).status_code == 200

    async def test_stays_quiet_for_a_material_that_was_never_attached(
        self, client, workspace, material
    ):
        response = await client.delete(
            f"/api/workspaces/{workspace['id']}/materials/{material['id']}"
        )

        assert response.status_code == 204

    async def test_answers_404_for_an_unknown_workspace(self, client, material):
        response = await client.delete(f"/api/workspaces/{uuid4()}/materials/{material['id']}")

        assert response.status_code == 404

    async def test_rejects_a_student_caller(
        self, client, workspace, material, student_account, student_credentials
    ):
        await client.post("/api/auth/login", json=student_credentials)

        response = await client.delete(
            f"/api/workspaces/{workspace['id']}/materials/{material['id']}"
        )

        assert response.status_code == 403
