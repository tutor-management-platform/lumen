import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine

from ..conftest import bearer, enrol, homework_of, outcomes

WORKSHEET_UPLOAD = {
    "fileName": "worksheet.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 2_048,
}
READING_LINK = {"kind": "LINK", "url": "https://example.com/reading", "name": "Reading"}
MATERIAL = {
    "title": "Present perfect",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}
ANSWER_UPLOAD = {"fileName": "answer.pdf", "mimeType": "application/pdf", "fileSizeBytes": 2_048}
ANSWER_LINK = {"kind": "LINK", "url": "https://docs.example.com/answer", "name": "My answer"}


async def titles(client, headers, query: str = "") -> list[tuple[str, str]]:
    response = await client.get(f"/api/v1/homeworks{query}", headers=headers)
    assert response.status_code == 200
    return [(item["title"], item["status"]) for item in response.json()["data"]["content"]]


class TestHomework:
    @pytest.fixture
    async def workspace(self, client, tutor) -> dict:
        response = await client.post("/api/v1/workspaces", json={"name": "Math"}, headers=tutor)
        return response.json()["data"]

    @pytest.fixture
    async def homework(self, client, tutor, workspace) -> dict:
        response = await client.post(
            "/api/v1/homeworks",
            json={
                "workspaceId": workspace["id"],
                "title": "Past simple",
                "description": "Exercises 1-5",
                "dueDate": "2026-11-20T18:00:00Z",
            },
            headers=tutor,
        )
        assert response.status_code == 201
        return response.json()["data"]

    class TestCreate:
        # GIVEN a tutor with a class
        # WHEN the tutor creates a homework in it
        # THEN the API returns the homework with the sent values and the status "to do"
        async def test_creates_a_homework_to_do(self, homework, workspace):
            assert {k: homework[k] for k in ("workspaceId", "title", "description", "status")} == {
                "workspaceId": workspace["id"],
                "title": "Past simple",
                "description": "Exercises 1-5",
                "status": "TODO",
            }

        # GIVEN a tutor with a class
        # WHEN the tutor creates a homework with an empty title or an impossible due date
        # THEN the API answers 400 and names the field
        @pytest.mark.parametrize(
            ("field", "value"),
            [
                ("title", ""),
                ("title", "   "),
                ("dueDate", "0001-01-01T00:00:00Z"),
                ("dueDate", "9999-12-31T23:59:59-01:00"),
            ],
        )
        async def test_rejects_an_invalid_homework(self, client, tutor, workspace, field, value):
            body = {"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"}

            response = await client.post(
                "/api/v1/homeworks", json=body | {field: value}, headers=tutor
            )

            assert response.status_code == 400
            assert [error["field"] for error in response.json()["errors"]] == [field]

        # GIVEN a class of another tutor
        # WHEN a homework is created in it
        # THEN the API answers 404
        async def test_answers_404_for_another_tutors_workspace(
            self, client, workspace, other_tutor
        ):
            response = await client.post(
                "/api/v1/homeworks",
                json={"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"},
                headers=other_tutor,
            )

            assert response.status_code == 404

    class TestList:
        # GIVEN a tutor with a homework
        # WHEN the tutor lists all homework and the homework of its class
        # THEN the homework is in both lists
        async def test_lists_the_homework_of_every_and_of_one_workspace(
            self, client, tutor, homework
        ):
            assert await titles(client, tutor) == [("Past simple", "TODO")]
            assert await titles(client, tutor, f"?workspaceId={homework['workspaceId']}") == [
                ("Past simple", "TODO")
            ]

        # GIVEN a homework of another tutor
        # WHEN the homework is listed without a class and with the foreign class
        # THEN the first list is empty, and the second request is answered with 404
        async def test_hides_the_homework_from_another_tutor(self, client, homework, other_tutor):
            assert await titles(client, other_tutor) == []
            response = await client.get(
                f"/api/v1/homeworks?workspaceId={homework['workspaceId']}", headers=other_tutor
            )
            assert response.status_code == 404

        # GIVEN a student who joins the class of one homework and not of another
        # WHEN the student lists the homework before and after, by class and by status
        # THEN only the homework of the joined class appears, and only for its own status
        async def test_shows_a_student_the_homework_of_the_workspaces_they_attend(
            self, client, tutor, student, homework
        ):
            await homework_of(client, tutor)
            assert await titles(client, student) == []

            await enrol(client, homework["id"], tutor, student)

            assert await titles(client, student) == [("Past simple", "TODO")]
            assert await titles(client, student, f"?workspaceId={homework['workspaceId']}") == [
                ("Past simple", "TODO")
            ]
            assert await titles(client, student, "?status=COMPLETED") == []

        # GIVEN a tutor with two homeworks due on different days
        # WHEN the tutor opens the second page of one item
        # THEN it has the homework that is due later and the right totals
        async def test_pages_in_due_date_order(self, client, tutor, homework):
            later = await homework_of(client, tutor, due=datetime(2026, 12, 1, tzinfo=UTC))

            response = await client.get("/api/v1/homeworks?page=1&size=1", headers=tutor)

            body = response.json()["data"]
            assert [item["id"] for item in body.pop("content")] == [later]
            assert body == {"page": 1, "size": 1, "totalElements": 2, "totalPages": 2}

        # GIVEN a tutor with a homework that has a long description
        # WHEN the tutor lists the homework
        # THEN a row has only the fields that the list shows, without the description
        async def test_sends_only_the_fields_of_a_row(self, client, tutor, homework):
            response = await client.get("/api/v1/homeworks", headers=tutor)

            [row] = response.json()["data"]["content"]
            assert row == {
                "id": homework["id"],
                "workspaceId": homework["workspaceId"],
                "title": "Past simple",
                "status": "TODO",
                "dueDate": "2026-11-20T18:00:00Z",
                "createdAt": homework["createdAt"],
            }

    class TestGet:
        @pytest.fixture
        async def other_student(self, client) -> dict[str, str]:
            return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")

        # GIVEN a tutor with a homework
        # WHEN the tutor opens the homework by its id
        # THEN the API returns every field of the homework, the same as on creation
        async def test_returns_the_homework_to_its_tutor(self, client, tutor, homework):
            response = await client.get(f"/api/v1/homeworks/{homework['id']}", headers=tutor)

            assert response.status_code == 200
            assert response.json()["data"] == homework

        # GIVEN a student who attends the class of a homework and has handed in nothing
        # WHEN the student opens the homework by its id
        # THEN the student gets the same fields as the tutor, without a submission
        async def test_returns_the_same_homework_to_a_student_of_the_workspace(
            self, client, tutor, student, homework
        ):
            await enrol(client, homework["id"], tutor, student)

            response = await client.get(f"/api/v1/homeworks/{homework['id']}", headers=student)

            assert response.status_code == 200
            assert response.json()["data"] == homework

        # GIVEN a homework of a class that another tutor owns
        # WHEN the other tutor opens it by its id and by an unknown one
        # THEN both answers are the same 404
        async def test_answers_another_tutor_like_a_missing_homework(
            self, client, homework, other_tutor
        ):
            answered = [
                await outcomes(
                    client, [("GET", f"/api/v1/homeworks/{hidden}", None)], hidden, other_tutor
                )
                for hidden in (homework["id"], str(uuid4()))
            ]

            assert answered[0] == answered[1]
            assert set(answered[0].values()) == {(404, "Homework not found: <id>")}

        # GIVEN a homework of a class that the student does not attend
        # WHEN the student opens it by its id
        # THEN the API answers 404
        async def test_answers_404_to_a_student_outside_the_workspace(
            self, client, tutor, other_student, homework
        ):
            await enrol(client, await homework_of(client, tutor), tutor, other_student)

            response = await client.get(
                f"/api/v1/homeworks/{homework['id']}", headers=other_student
            )

            assert response.status_code == 404

    class TestUpdate:
        # GIVEN a tutor with a homework
        # WHEN the tutor sends a new title and a new status
        # THEN the API answers 204, and the list has both
        async def test_changes_the_title_and_status(self, client, tutor, homework):
            response = await client.patch(
                f"/api/v1/homeworks/{homework['id']}",
                json={"title": "Irregular verbs", "status": "COMPLETED"},
                headers=tutor,
            )

            assert response.status_code == 204
            assert await titles(client, tutor) == [("Irregular verbs", "COMPLETED")]

        # GIVEN a homework with a due date
        # WHEN the tutor moves the due date to the evening of another day
        # THEN the homework has exactly the new instant
        async def test_moves_the_due_date(self, client, tutor, homework):
            response = await client.patch(
                f"/api/v1/homeworks/{homework['id']}",
                json={"dueDate": "2026-11-21T23:59:00+01:00"},
                headers=tutor,
            )

            assert response.status_code == 204
            [stored] = (await client.get("/api/v1/homeworks", headers=tutor)).json()["data"][
                "content"
            ]
            assert stored["dueDate"] == "2026-11-21T22:59:00Z"

        # GIVEN a homework with a due date
        # WHEN the tutor updates it with the due date left out or sent as null
        # THEN the due date stays when it is left out and is removed when it is null
        @pytest.mark.parametrize(
            ("payload", "due_date"),
            [({"title": "Irregular verbs"}, "2026-11-20T18:00:00Z"), ({"dueDate": None}, None)],
            ids=["left-out", "sent-as-null"],
        )
        async def test_removes_the_due_date_only_when_it_is_sent_as_null(
            self, client, tutor, homework, payload, due_date
        ):
            response = await client.patch(
                f"/api/v1/homeworks/{homework['id']}", json=payload, headers=tutor
            )

            assert response.status_code == 204
            [stored] = (await client.get("/api/v1/homeworks", headers=tutor)).json()["data"][
                "content"
            ]
            assert stored["dueDate"] == due_date

        # GIVEN a homework of the tutor
        # WHEN the tutor sends null for a required field, a title of spaces or an impossible date
        # THEN the API answers 400
        @pytest.mark.parametrize(
            "change",
            [
                {"title": None},
                {"description": None},
                {"status": None},
                {"title": "   "},
                {"dueDate": "9999-12-31T23:59:59-01:00"},
            ],
        )
        async def test_rejects_an_invalid_change(self, client, tutor, homework, change):
            response = await client.patch(
                f"/api/v1/homeworks/{homework['id']}", json=change, headers=tutor
            )

            assert response.status_code == 400

        # GIVEN a homework of another tutor
        # WHEN it is updated
        # THEN the API answers 404
        async def test_answers_404_for_another_tutors_homework(self, client, homework, other_tutor):
            response = await client.patch(
                f"/api/v1/homeworks/{homework['id']}", json={"title": "Mine"}, headers=other_tutor
            )

            assert response.status_code == 404

    class TestDelete:
        # GIVEN a tutor with a homework
        # WHEN the tutor deletes it
        # THEN the API answers 204, and the list is empty
        async def test_deletes_the_homework(self, client, tutor, homework):
            response = await client.delete(f"/api/v1/homeworks/{homework['id']}", headers=tutor)

            assert response.status_code == 204
            assert await titles(client, tutor) == []

        # GIVEN a homework of another tutor
        # WHEN it is deleted
        # THEN the API answers 404, and the homework stays
        async def test_answers_404_for_another_tutors_homework(
            self, client, tutor, homework, other_tutor
        ):
            response = await client.delete(
                f"/api/v1/homeworks/{homework['id']}", headers=other_tutor
            )

            assert response.status_code == 404
            assert await titles(client, tutor) == [("Past simple", "TODO")]


async def material_of(client, headers) -> str:
    response = await client.post("/api/v1/materials", json=MATERIAL, headers=headers)
    return response.json()["data"]["material"]["id"]


def attachments_url(homework_id: str, tail: str = "attachments") -> str:
    return f"/api/v1/homeworks/{homework_id}/{tail}"


async def reserve_worksheet(client, homework_id: str, headers) -> dict:
    response = await client.post(
        attachments_url(homework_id, "attachments/uploads"), json=WORKSHEET_UPLOAD, headers=headers
    )
    assert response.status_code == 201
    return response.json()["data"]


async def attach_file(client, homework_id: str, headers, file_storage) -> dict:
    upload = await reserve_worksheet(client, homework_id, headers)
    file_storage.finish_upload(upload["key"])
    response = await client.post(
        attachments_url(homework_id),
        json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["data"]


class TestHomeworkAttachments:
    @pytest.fixture
    async def homework(self, client, tutor) -> str:
        return await homework_of(client, tutor)

    @pytest.fixture
    async def material(self, client, tutor) -> str:
        return await material_of(client, tutor)

    class TestUpload:
        # GIVEN a tutor with a homework
        # WHEN the tutor reserves an upload for it
        # THEN the API returns a signed link for the homework, and nothing is attached yet
        async def test_reserves_an_upload_without_storing_anything(self, client, homework, tutor):
            upload = await reserve_worksheet(client, homework, tutor)

            assert upload["key"].startswith(f"homeworks/{homework}/")
            assert upload["url"].startswith(f"https://storage.test/homeworks/{homework}/")
            assert upload["requiredHeaders"]["Content-Type"] == "application/pdf"
            assert (await client.get(attachments_url(homework), headers=tutor)).json()["data"] == []

        # GIVEN a file that the tutor has uploaded for a homework
        # WHEN the tutor attaches it
        # THEN the API returns its name, type and size, and the homework has this attachment
        async def test_attaches_the_file_once_it_is_uploaded(
            self, client, homework, tutor, file_storage
        ):
            attachment = await attach_file(client, homework, tutor, file_storage)

            assert attachment["kind"] == "FILE"
            assert attachment["source"] == "UPLOAD"
            assert attachment["name"] == "worksheet.pdf"
            assert (attachment["mimeType"], attachment["fileSizeBytes"]) == (
                "application/pdf",
                2_048,
            )
            assert "url" not in attachment
            listing = await client.get(attachments_url(homework), headers=tutor)
            assert [item["id"] for item in listing.json()["data"]] == [attachment["id"]]

        # GIVEN a reserved key without an uploaded file
        # WHEN the tutor attaches it
        # THEN the API answers 409, and the homework has no attachments
        async def test_waits_for_the_upload_to_finish(self, client, homework, tutor):
            upload = await reserve_worksheet(client, homework, tutor)

            response = await client.post(
                attachments_url(homework),
                json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
                headers=tutor,
            )

            assert response.status_code == 409
            assert (await client.get(attachments_url(homework), headers=tutor)).json()["data"] == []

        # GIVEN a file uploaded for one homework
        # WHEN the tutor attaches it to another homework
        # THEN the API answers 400
        async def test_refuses_a_key_of_another_homework(
            self, client, homework, tutor, file_storage
        ):
            other = await homework_of(client, tutor)
            upload = await reserve_worksheet(client, other, tutor)
            file_storage.finish_upload(upload["key"])

            response = await client.post(
                attachments_url(homework),
                json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
                headers=tutor,
            )

            assert response.status_code == 400

        # GIVEN a file that is already attached to the homework
        # WHEN the tutor attaches the same upload again
        # THEN the API answers 409
        async def test_attaches_one_upload_once(self, client, homework, tutor, file_storage):
            upload = await reserve_worksheet(client, homework, tutor)
            file_storage.finish_upload(upload["key"])
            body = {"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"}

            first = await client.post(attachments_url(homework), json=body, headers=tutor)
            again = await client.post(attachments_url(homework), json=body, headers=tutor)

            assert (first.status_code, again.status_code) == (201, 409)

    class TestAttach:
        # GIVEN a tutor with a homework
        # WHEN the tutor attaches a link
        # THEN the API returns the address and the name without any details of a file
        async def test_attaches_a_link_right_away(self, client, homework, tutor):
            response = await client.post(
                attachments_url(homework), json=READING_LINK, headers=tutor
            )

            assert response.status_code == 201
            body = response.json()["data"]
            assert set(body) == {"id", "kind", "source", "name", "attachedAt", "url"}
            assert body["url"] == "https://example.com/reading"
            assert body["name"] == "Reading"

        # GIVEN an attachment with a wrong address, without a needed field or of an unknown kind
        # WHEN the tutor attaches it
        # THEN the API answers 400
        @pytest.mark.parametrize(
            "payload",
            [
                {"kind": "LINK", "url": "ftp://example.com/a"},
                {"kind": "LINK", "url": "http://[::1"},
                {"kind": "LINK", "url": "https://example.com/" + "a" * 2048},
                {"kind": "LINK"},
                {"kind": "FILE", "fileName": "a.pdf"},
                {"kind": "FILE", "key": "homeworks/x/y.pdf"},
                {"kind": "NOTE", "url": "https://example.com"},
            ],
        )
        async def test_rejects_an_invalid_payload(self, client, homework, tutor, payload):
            response = await client.post(attachments_url(homework), json=payload, headers=tutor)

            assert response.status_code == 400

        # GIVEN a homework and a material of the tutor
        # WHEN the tutor attaches the material twice
        # THEN the first answer has the material as an item of the library, and the second is 409
        async def test_attaches_a_library_material_once(self, client, homework, material, tutor):
            first = await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )
            again = await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )

            assert first.status_code == 201
            assert first.json()["data"]["source"] == "LIBRARY"
            assert first.json()["data"]["name"] == "Present perfect"
            assert again.status_code == 409

    class TestList:
        # GIVEN a link, a material and a file attached one after another
        # WHEN the tutor opens the attachments
        # THEN they are returned in the order they were attached, with their source
        async def test_merges_uploads_and_library_items_in_attach_order(
            self, client, homework, material, tutor, file_storage
        ):
            await client.post(attachments_url(homework), json=READING_LINK, headers=tutor)
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )
            await attach_file(client, homework, tutor, file_storage)

            response = await client.get(attachments_url(homework), headers=tutor)

            assert response.status_code == 200
            assert [(item["kind"], item["source"]) for item in response.json()["data"]] == [
                ("LINK", "UPLOAD"),
                ("FILE", "LIBRARY"),
                ("FILE", "UPLOAD"),
            ]

    class TestDownload:
        # GIVEN a homework with an uploaded file
        # WHEN the tutor downloads it
        # THEN the API returns a signed link
        async def test_signs_a_one_off_file(self, client, homework, tutor, file_storage):
            attachment = await attach_file(client, homework, tutor, file_storage)

            response = await client.get(
                f"{attachments_url(homework)}/{attachment['id']}/download-url", headers=tutor
            )

            assert response.status_code == 200
            assert response.json()["data"]["url"].startswith("https://storage.test/")

        # GIVEN a homework with an attached material
        # WHEN the tutor downloads it
        # THEN the API answers 200
        async def test_signs_a_library_material(self, client, homework, material, tutor):
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )

            response = await client.get(
                f"{attachments_url(homework)}/{material}/download-url", headers=tutor
            )

            assert response.status_code == 200

        # GIVEN a homework with an attached link
        # WHEN the tutor downloads it
        # THEN the API answers 400
        async def test_has_nothing_to_download_for_a_link(self, client, homework, tutor):
            link = (
                await client.post(attachments_url(homework), json=READING_LINK, headers=tutor)
            ).json()["data"]

            response = await client.get(
                f"{attachments_url(homework)}/{link['id']}/download-url", headers=tutor
            )

            assert response.status_code == 400

    class TestDetach:
        # GIVEN a homework with an uploaded file
        # WHEN the tutor detaches it
        # THEN the attachment is gone, and its file is deleted
        async def test_removes_a_one_off_file_and_its_object(
            self, client, homework, tutor, file_storage, outbox_relay
        ):
            attachment = await attach_file(client, homework, tutor, file_storage)

            response = await client.delete(
                f"{attachments_url(homework)}/{attachment['id']}", headers=tutor
            )

            assert response.status_code == 204
            assert (await client.get(attachments_url(homework), headers=tutor)).json()["data"] == []
            await outbox_relay()
            assert file_storage.deleted == list(file_storage.reserved)

        # GIVEN a homework with an attached material
        # WHEN the tutor detaches it
        # THEN the attachment is gone, and the material and its file stay in the library
        async def test_unlinks_a_library_material_and_keeps_it(
            self, client, homework, material, tutor, file_storage, outbox_relay
        ):
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )

            response = await client.delete(f"{attachments_url(homework)}/{material}", headers=tutor)

            assert response.status_code == 204
            assert (await client.get(attachments_url(homework), headers=tutor)).json()["data"] == []
            assert (
                await client.get(f"/api/v1/materials/{material}", headers=tutor)
            ).status_code == 200
            await outbox_relay()
            assert file_storage.deleted == []

        # GIVEN a homework with an attached material
        # WHEN the tutor detaches it twice
        # THEN the API answers 204 both times
        async def test_is_idempotent(self, client, homework, material, tutor):
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )

            first = await client.delete(f"{attachments_url(homework)}/{material}", headers=tutor)
            second = await client.delete(f"{attachments_url(homework)}/{material}", headers=tutor)

            assert (first.status_code, second.status_code) == (204, 204)

    class TestDeleteHomework:
        # GIVEN a homework with a file, a material and an upload that was never attached
        # WHEN the tutor deletes the homework
        # THEN all files in its folder are deleted, and the material stays
        async def test_removes_the_attachments_and_their_objects(
            self, client, homework, material, tutor, file_storage, outbox_relay
        ):
            await attach_file(client, homework, tutor, file_storage)
            stray = await reserve_worksheet(client, homework, tutor)
            file_storage.finish_upload(stray["key"])
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )

            response = await client.delete(f"/api/v1/homeworks/{homework}", headers=tutor)

            assert response.status_code == 204
            await outbox_relay()
            assert sorted(file_storage.deleted) == sorted(
                key for key in file_storage.reserved if key.startswith(f"homeworks/{homework}/")
            )
            assert (
                await client.get(f"/api/v1/materials/{material}", headers=tutor)
            ).status_code == 200

    class TestScoping:
        # GIVEN a homework of another tutor
        # WHEN its attachments are opened, added and reserved
        # THEN the API answers 404 each time
        async def test_another_tutor_cannot_see_the_homework(self, client, homework, other_tutor):
            requests = [
                client.get(attachments_url(homework), headers=other_tutor),
                client.post(attachments_url(homework), json=READING_LINK, headers=other_tutor),
                client.post(
                    attachments_url(homework, "attachments/uploads"),
                    json=WORKSHEET_UPLOAD,
                    headers=other_tutor,
                ),
            ]
            for request in requests:
                assert (await request).status_code == 404

        # GIVEN a homework of another tutor with a file
        # WHEN the file is downloaded and detached
        # THEN the API answers 404 both times, and the file stays
        async def test_another_tutor_cannot_detach_or_download(
            self, client, homework, tutor, other_tutor, file_storage, outbox_relay
        ):
            attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]

            download = await client.get(
                f"{attachments_url(homework)}/{attachment_id}/download-url", headers=other_tutor
            )
            detach = await client.delete(
                f"{attachments_url(homework)}/{attachment_id}", headers=other_tutor
            )

            assert (download.status_code, detach.status_code) == (404, 404)
            await outbox_relay()
            assert file_storage.deleted == []
            listing = await client.get(attachments_url(homework), headers=tutor)
            assert len(listing.json()["data"]) == 1

        # GIVEN a material of another tutor
        # WHEN the tutor attaches it to the own homework
        # THEN the API answers 404
        async def test_cannot_attach_another_tutors_material(
            self, client, homework, tutor, other_tutor
        ):
            foreign = await material_of(client, other_tutor)

            response = await client.post(
                attachments_url(homework, "materials"), json={"materialId": foreign}, headers=tutor
            )

            assert response.status_code == 404

        # GIVEN a material of another tutor that is not attached
        # WHEN the tutor downloads it through the own homework
        # THEN the API answers 404
        async def test_cannot_download_another_tutors_material_by_its_id(
            self, client, homework, tutor, other_tutor
        ):
            foreign = await material_of(client, other_tutor)

            response = await client.get(
                f"{attachments_url(homework)}/{foreign}/download-url", headers=tutor
            )

            assert response.status_code == 404

        # GIVEN a homework with a file and a student who does not attend its class
        # WHEN the student opens the attachments and downloads the file
        # THEN the API answers 404 both times
        async def test_a_student_outside_the_workspace_cannot_see_the_attachments(
            self, client, homework, tutor, student, file_storage
        ):
            attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]

            listing = await client.get(attachments_url(homework), headers=student)
            download = await client.get(
                f"{attachments_url(homework)}/{attachment_id}/download-url", headers=student
            )

            assert (listing.status_code, download.status_code) == (404, 404)

        # GIVEN a student who attends the class of the homework
        # WHEN the student attaches a link and reserves an upload
        # THEN the API answers 403 both times
        async def test_students_cannot_change_the_attachments(
            self, client, homework, tutor, student
        ):
            await enrol(client, homework, tutor, student)

            assert (
                await client.post(attachments_url(homework), json=READING_LINK, headers=student)
            ).status_code == 403
            assert (
                await client.post(
                    attachments_url(homework, "attachments/uploads"),
                    json=WORKSHEET_UPLOAD,
                    headers=student,
                )
            ).status_code == 403

    class TestStudentReading:
        # GIVEN a homework with a file, a link and a material
        # WHEN a student of the class opens the attachments
        # THEN the student gets the same list as the tutor
        async def test_a_member_lists_the_same_attachments_as_the_tutor(
            self, client, homework, material, tutor, student, file_storage
        ):
            await attach_file(client, homework, tutor, file_storage)
            await client.post(attachments_url(homework), json=READING_LINK, headers=tutor)
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )
            await enrol(client, homework, tutor, student)

            listing = await client.get(attachments_url(homework), headers=student)

            assert listing.status_code == 200
            assert (
                listing.json()["data"]
                == (await client.get(attachments_url(homework), headers=tutor)).json()["data"]
            )
            assert [item["source"] for item in listing.json()["data"]] == [
                "UPLOAD",
                "UPLOAD",
                "LIBRARY",
            ]

        # GIVEN a homework with a file and a material
        # WHEN a student of the class downloads both
        # THEN the API returns a signed link for each of them
        async def test_a_member_downloads_a_file_and_a_library_material(
            self, client, homework, material, tutor, student, file_storage
        ):
            attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]
            await client.post(
                attachments_url(homework, "materials"), json={"materialId": material}, headers=tutor
            )
            await enrol(client, homework, tutor, student)

            upload = await client.get(
                f"{attachments_url(homework)}/{attachment_id}/download-url", headers=student
            )
            library = await client.get(
                f"{attachments_url(homework)}/{material}/download-url", headers=student
            )

            assert (upload.status_code, library.status_code) == (200, 200)
            assert upload.json()["data"]["url"].startswith(
                f"https://storage.test/homeworks/{homework}/"
            )

        # GIVEN a student who attends another class of the same tutor
        # WHEN the student opens the attachments and downloads the file
        # THEN the API answers 404 both times
        async def test_a_member_of_another_workspace_of_the_tutor_cannot_see_them(
            self, client, homework, tutor, student, file_storage
        ):
            attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]
            await enrol(client, await homework_of(client, tutor), tutor, student)

            listing = await client.get(attachments_url(homework), headers=student)
            download = await client.get(
                f"{attachments_url(homework)}/{attachment_id}/download-url", headers=student
            )

            assert (listing.status_code, download.status_code) == (404, 404)


def own_url(homework_id: str, tail: str = "") -> str:
    return f"/api/v1/homeworks/{homework_id}/submission{tail}"


async def submit(client, homework_id: str, headers, answer: str | None = None):
    return await client.post(
        own_url(homework_id, "/submit"), json={"answer": answer}, headers=headers
    )


async def add(client, homework_id: str, headers, body: dict) -> dict:
    response = await client.post(own_url(homework_id, "/attachments"), json=body, headers=headers)
    assert response.status_code == 201
    return response.json()["data"]


async def reserve_answer(client, homework_id: str, headers) -> dict:
    response = await client.post(
        own_url(homework_id, "/attachments/uploads"), json=ANSWER_UPLOAD, headers=headers
    )
    assert response.status_code == 201
    return response.json()["data"]


async def upload(client, homework_id: str, headers, file_storage) -> dict:
    key = (await reserve_answer(client, homework_id, headers))["key"]
    file_storage.finish_upload(key)
    return await add(
        client, homework_id, headers, {"kind": "FILE", "key": key, "fileName": "answer.pdf"}
    )


async def workspace_of(client, homework_id: str, tutor) -> str:
    homeworks = (await client.get("/api/v1/homeworks", headers=tutor)).json()["data"]["content"]
    return next(item["workspaceId"] for item in homeworks if item["id"] == homework_id)


class TestHomeworkSubmission:
    @pytest.fixture
    async def other_student(self, client) -> dict[str, str]:
        return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")

    @pytest.fixture
    async def homework(self, client, tutor, student) -> str:
        homework_id = await homework_of(client, tutor)
        await enrol(client, homework_id, tutor, student)
        return homework_id

    class TestAttachments:
        # GIVEN a student with a homework
        # WHEN the student reserves an upload, uploads the file and attaches it
        # THEN the key is in the folder of the submission, and only the last step adds the file
        async def test_a_file_is_reserved_under_the_submission_and_attached_once_uploaded(
            self, client, homework, student, file_storage
        ):
            reserved = await reserve_answer(client, homework, student)
            submission = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert reserved["key"].startswith(
                f"homeworks/{homework}/submissions/{submission['id']}/"
            )
            assert reserved["key"].endswith(".pdf")
            assert submission["attachments"] == []

            file_storage.finish_upload(reserved["key"])
            attachment = await add(
                client,
                homework,
                student,
                {"kind": "FILE", "key": reserved["key"], "fileName": "a.pdf"},
            )

            assert (attachment["kind"], attachment["name"]) == ("FILE", "a.pdf")
            assert attachment["fileSizeBytes"] == 2_048
            submission = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert submission["status"] == "DRAFT"
            assert submission["attachments"] == [attachment]

        # GIVEN a reserved key without an uploaded file
        # WHEN the student attaches it
        # THEN the API answers 409, and the submission has no attachments
        async def test_a_file_that_is_not_uploaded_leaves_no_attachment(
            self, client, homework, student
        ):
            key = (await reserve_answer(client, homework, student))["key"]

            response = await client.post(
                own_url(homework, "/attachments"),
                json={"kind": "FILE", "key": key, "fileName": "answer.pdf"},
                headers=student,
            )

            assert response.status_code == 409
            own = await client.get(own_url(homework), headers=student)
            assert own.json()["data"]["attachments"] == []

        # GIVEN a student with a homework
        # WHEN the student attaches a link
        # THEN the API returns its address
        async def test_a_link_needs_no_upload(self, client, homework, student):
            attachment = await add(client, homework, student, ANSWER_LINK)

            assert attachment["url"] == ANSWER_LINK["url"]

        # GIVEN a student with a homework
        # WHEN the student attaches a file and a link
        # THEN both are in the same submission
        async def test_files_and_links_share_one_submission(
            self, client, homework, student, file_storage
        ):
            await upload(client, homework, student, file_storage)
            await add(client, homework, student, ANSWER_LINK)

            submission = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert [item["kind"] for item in submission["attachments"]] == ["FILE", "LINK"]

        # GIVEN a student who has not started the homework
        # WHEN the student sends three attachments at the same time
        # THEN all three are accepted and are in the same submission
        async def test_parallel_first_attachments_open_one_submission(
            self, client, homework, student
        ):
            responses = await asyncio.gather(
                *(
                    client.post(
                        own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student
                    )
                    for _ in range(3)
                )
            )

            assert [response.status_code for response in responses] == [201, 201, 201]
            submission = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert len(submission["attachments"]) == 3

        # GIVEN a student with a homework
        # WHEN the student attaches a link that is not a web address
        # THEN the API answers 400
        async def test_rejects_a_link_that_is_not_a_web_address(self, client, homework, student):
            response = await client.post(
                own_url(homework, "/attachments"),
                json=ANSWER_LINK | {"url": "javascript:alert(1)"},
                headers=student,
            )

            assert response.status_code == 400

        # GIVEN a submission with a file
        # WHEN the student removes the file
        # THEN the attachment is gone, and its file is deleted
        async def test_removes_a_file_and_its_object(
            self, client, homework, student, file_storage, outbox_relay
        ):
            attachment = await upload(client, homework, student, file_storage)

            response = await client.delete(
                own_url(homework, f"/attachments/{attachment['id']}"), headers=student
            )

            assert response.status_code == 204
            await outbox_relay()
            assert len(file_storage.deleted) == 1
            own = await client.get(own_url(homework), headers=student)
            assert own.json()["data"]["attachments"] == []

        # GIVEN a submission with a file
        # WHEN the student downloads the file
        # THEN the API returns a signed link
        async def test_signs_the_students_own_file(self, client, homework, student, file_storage):
            attachment = await upload(client, homework, student, file_storage)

            response = await client.get(
                own_url(homework, f"/attachments/{attachment['id']}/download-url"), headers=student
            )

            assert response.status_code == 200
            assert response.json()["data"]["url"].startswith(
                f"https://storage.test/homeworks/{homework}/"
            )

        # GIVEN a student who has not started the homework
        # WHEN the student opens the submission
        # THEN the API answers 200 with an empty body
        async def test_nothing_is_there_before_the_first_action(self, client, homework, student):
            response = await client.get(own_url(homework), headers=student)

            assert response.status_code == 200
            assert response.json()["data"] is None

    class TestSubmit:
        # GIVEN a homework that is due tomorrow
        # WHEN the student hands in only an answer
        # THEN the submission has the answer, the time and the status "on time"
        async def test_an_answer_alone_is_accepted_on_time(self, client, tutor, student):
            homework = await homework_of(client, tutor, due=datetime.now(UTC) + timedelta(days=1))
            await enrol(client, homework, tutor, student)

            response = await submit(client, homework, student, "x = 4")

            assert response.status_code == 200
            body = response.json()["data"]
            assert (body["status"], body["answer"]) == ("SUBMITTED_ON_TIME", "x = 4")
            assert body["submittedAt"] is not None

        # GIVEN a homework that was due an hour ago
        # WHEN the student hands it in
        # THEN the submission is accepted with the status "late"
        async def test_after_the_due_date_it_is_recorded_as_late(
            self, client, tutor, student, file_storage
        ):
            homework = await homework_of(client, tutor, due=datetime.now(UTC) - timedelta(hours=1))
            await enrol(client, homework, tutor, student)
            await upload(client, homework, student, file_storage)

            response = await submit(client, homework, student)

            assert response.status_code == 200
            assert response.json()["data"]["status"] == "SUBMITTED_LATE"

        # GIVEN a homework whose deadline is later on the same day
        # WHEN the student hands it in
        # THEN the submission has the status "on time"
        async def test_on_the_due_day_before_the_deadline_it_is_on_time(
            self, client, tutor, student
        ):
            homework = await homework_of(
                client, tutor, due=datetime.now(UTC) + timedelta(minutes=5)
            )
            await enrol(client, homework, tutor, student)

            response = await submit(client, homework, student, "x = 4")

            assert response.json()["data"]["status"] == "SUBMITTED_ON_TIME"

        # GIVEN a homework without a due date
        # WHEN the student hands it in
        # THEN the submission has the status "on time"
        async def test_without_a_due_date_it_is_on_time(self, client, homework, student):
            await add(client, homework, student, ANSWER_LINK)

            response = await submit(client, homework, student)

            assert response.json()["data"]["status"] == "SUBMITTED_ON_TIME"

        # GIVEN a student who has not started the homework
        # WHEN the student hands it in with a blank answer
        # THEN the API answers 400, and no submission is created
        async def test_needs_an_answer_or_an_attachment(self, client, homework, student):
            response = await submit(client, homework, student, "   ")

            assert response.status_code == 400
            assert (await client.get(own_url(homework), headers=student)).json()["data"] is None

        # GIVEN a homework that is already handed in
        # WHEN the student attaches a link and hands it in with another answer
        # THEN the submission has the new answer and the link
        async def test_stays_editable_and_a_resubmit_replaces_the_answer(
            self, client, homework, student
        ):
            await submit(client, homework, student, "first")
            await add(client, homework, student, ANSWER_LINK)

            response = await submit(client, homework, student, "second")

            body = response.json()["data"]
            assert body["answer"] == "second"
            assert [item["kind"] for item in body["attachments"]] == ["LINK"]

        # GIVEN a homework that is already handed in
        # WHEN the student attaches a link
        # THEN the submission is a draft again and has no time of handing in
        async def test_a_change_after_submitting_takes_it_back_to_draft(
            self, client, homework, student
        ):
            await submit(client, homework, student, "done")

            await add(client, homework, student, ANSWER_LINK)

            body = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert (body["status"], body["submittedAt"]) == ("DRAFT", None)

        # GIVEN two students of one class
        # WHEN each of them hands in the same homework
        # THEN the answer of the first student stays
        async def test_a_classmate_cannot_submit_for_the_student(
            self, client, homework, tutor, student, other_student
        ):
            await enrol(client, homework, tutor, other_student)
            await submit(client, homework, student, "mine")

            await submit(client, homework, other_student, "theirs")

            own = await client.get(own_url(homework), headers=student)
            assert own.json()["data"]["answer"] == "mine"

    class TestScoping:
        # GIVEN a tutor with a homework
        # WHEN the tutor opens, changes and hands in a submission as a student does
        # THEN the API answers 403 each time
        async def test_tutors_are_refused(self, client, homework, tutor):
            assert (await client.get(own_url(homework), headers=tutor)).status_code == 403
            assert (
                await client.post(
                    own_url(homework, "/attachments"), json=ANSWER_LINK, headers=tutor
                )
            ).status_code == 403
            assert (await submit(client, homework, tutor, "x")).status_code == 403

        # GIVEN a student who does not attend the class of the homework
        # WHEN the student reserves an upload and hands in an answer
        # THEN the API answers 404 both times
        async def test_a_student_outside_the_workspace_can_neither_start_nor_submit(
            self, client, homework, other_student
        ):
            started = await client.post(
                own_url(homework, "/attachments/uploads"), json=ANSWER_UPLOAD, headers=other_student
            )
            submitted = await submit(client, homework, other_student, "x")

            assert (started.status_code, submitted.status_code) == (404, 404)

        # GIVEN a student who attends another class of the same tutor
        # WHEN the student attaches a link to the homework
        # THEN the API answers 404
        async def test_a_student_of_another_workspace_of_the_tutor_cannot_reach_it(
            self, client, tutor, student, other_student
        ):
            homework = await homework_of(client, tutor)
            await enrol(client, homework, tutor, student)
            await enrol(client, await homework_of(client, tutor), tutor, other_student)

            response = await client.post(
                own_url(homework, "/attachments"), json=ANSWER_LINK, headers=other_student
            )

            assert response.status_code == 404

        # GIVEN two students of one class, and a file in the submission of the first
        # WHEN the second student opens the submission, downloads the file and removes it
        # THEN the student sees no submission, both other answers are 404, and the file stays
        async def test_classmates_never_see_each_others_submission(
            self, client, homework, tutor, student, other_student, file_storage, outbox_relay
        ):
            await enrol(client, homework, tutor, other_student)
            attachment_id = (await upload(client, homework, student, file_storage))["id"]

            theirs = await client.get(own_url(homework), headers=other_student)
            download = await client.get(
                own_url(homework, f"/attachments/{attachment_id}/download-url"),
                headers=other_student,
            )
            removal = await client.delete(
                own_url(homework, f"/attachments/{attachment_id}"), headers=other_student
            )

            assert theirs.json()["data"] is None
            assert (download.status_code, removal.status_code) == (404, 404)
            await outbox_relay()
            assert file_storage.deleted == []
            own = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert [item["id"] for item in own["attachments"]] == [attachment_id]

        # GIVEN two students of one class
        # WHEN one attaches a file and the other a link
        # THEN each has a separate submission with only the own attachment
        async def test_a_classmates_own_submission_stays_separate(
            self, client, homework, tutor, student, other_student, file_storage
        ):
            await enrol(client, homework, tutor, other_student)
            await upload(client, homework, student, file_storage)
            await add(client, homework, other_student, ANSWER_LINK)

            mine = (await client.get(own_url(homework), headers=student)).json()["data"]
            theirs = (await client.get(own_url(homework), headers=other_student)).json()["data"]

            assert mine["id"] != theirs["id"]
            assert [item["kind"] for item in mine["attachments"]] == ["FILE"]
            assert [item["kind"] for item in theirs["attachments"]] == ["LINK"]

    class TestArchivedWorkspace:
        # GIVEN a student with a draft in a class that was archived
        # WHEN the student changes the draft, hands it in and opens it
        # THEN each change is answered with 409, and the draft is still readable
        async def test_a_student_reads_but_no_longer_changes_their_submission(
            self, client, homework, tutor, student
        ):
            await add(client, homework, student, ANSWER_LINK)
            await client.patch(
                f"/api/v1/workspaces/{await workspace_of(client, homework, tutor)}/archive",
                headers=tutor,
            )

            reserved = await client.post(
                own_url(homework, "/attachments/uploads"), json=ANSWER_UPLOAD, headers=student
            )
            added = await client.post(
                own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student
            )
            submitted = await submit(client, homework, student, "x")

            assert (reserved.status_code, added.status_code, submitted.status_code) == (
                409,
                409,
                409,
            )
            body = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert (body["status"], len(body["attachments"])) == ("DRAFT", 1)

    class TestLeavingTheWorkspace:
        # GIVEN a student who has handed in a homework
        # WHEN the tutor removes the student from the class
        # THEN the API answers 409, and the submission stays
        async def test_a_student_with_submitted_work_cannot_be_removed(
            self, client, homework, tutor, student
        ):
            await submit(client, homework, student, "x = 4")
            workspace_id = await workspace_of(client, homework, tutor)
            student_id = (await client.get("/api/v1/users/me", headers=student)).json()["data"][
                "id"
            ]
            roster = (await client.get("/api/v1/students", headers=tutor)).json()["data"]["content"]
            tutor_student_id = next(
                item["id"] for item in roster if item["studentId"] == student_id
            )

            response = await client.delete(
                f"/api/v1/workspaces/{workspace_id}/students/{tutor_student_id}", headers=tutor
            )

            assert response.status_code == 409
            own = await client.get(own_url(homework), headers=student)
            assert own.json()["data"]["answer"] == "x = 4"


def review_url(homework_id: str, tail: str = "") -> str:
    return f"/api/v1/homeworks/{homework_id}/submissions{tail}"


async def hand_in(client, homework_id: str, headers, answer: str = "x = 4") -> dict:
    response = await client.post(
        own_url(homework_id, "/submit"), json={"answer": answer}, headers=headers
    )
    assert response.status_code == 200
    return response.json()["data"]


async def grade(client, homework_id: str, submission_id: str, headers, body: dict):
    return await client.put(
        review_url(homework_id, f"/{submission_id}/grade"), json=body, headers=headers
    )


class TestHomeworkReview:
    @pytest.fixture
    async def other_student(self, client) -> dict[str, str]:
        return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")

    @pytest.fixture
    async def homework(self, client, tutor, student, other_student) -> str:
        homework_id = await homework_of(client, tutor)
        await enrol(client, homework_id, tutor, student)
        await enrol(client, homework_id, tutor, other_student)
        return homework_id

    class TestList:
        # GIVEN two students of a class, one of whom has handed in the homework
        # WHEN the tutor opens the submissions
        # THEN both students are listed, and only the first has a submission
        async def test_lists_every_member_with_their_submission_or_none(
            self, client, homework, tutor, student
        ):
            submitted = await hand_in(client, homework, student)

            response = await client.get(review_url(homework), headers=tutor)

            assert response.status_code == 200
            by_email = {item["email"]: item["submission"] for item in response.json()["data"]}
            assert by_email["mary@lumen.io"] is None
            assert by_email["john@lumen.io"]["id"] == submitted["id"]
            assert by_email["john@lumen.io"]["status"] == "SUBMITTED_ON_TIME"
            assert by_email["john@lumen.io"]["grade"] is None

        # GIVEN a student with a draft
        # WHEN the tutor opens the submissions
        # THEN the student is listed without a submission
        async def test_a_draft_counts_as_not_submitted(self, client, homework, tutor, student):
            await client.post(own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student)

            entries = (await client.get(review_url(homework), headers=tutor)).json()["data"]

            assert [item["submission"] for item in entries] == [None, None]

        # GIVEN a submission that is already graded
        # WHEN the tutor opens the submissions
        # THEN it is listed as reviewed with its grade
        async def test_shows_the_current_grade(self, client, homework, tutor, student):
            submitted = await hand_in(client, homework, student)
            await grade(client, homework, submitted["id"], tutor, {"grade": 7})

            entries = (await client.get(review_url(homework), headers=tutor)).json()["data"]

            graded = next(item["submission"] for item in entries if item["submission"])
            assert (graded["status"], graded["grade"]) == ("REVIEWED", 7)

        # GIVEN a homework of another tutor
        # WHEN its submissions are opened
        # THEN the API answers 404
        async def test_hides_another_tutors_homework(self, client, homework, other_tutor):
            response = await client.get(review_url(homework), headers=other_tutor)

            assert response.status_code == 404

        # GIVEN a student who has handed in a homework
        # WHEN the student opens the list of the tutor and grades the submission
        # THEN the API answers 403 both times
        async def test_rejects_a_student_caller(self, client, homework, student):
            submitted = await hand_in(client, homework, student)

            listed = await client.get(review_url(homework), headers=student)
            graded = await grade(client, homework, submitted["id"], student, {"grade": 10})

            assert (listed.status_code, graded.status_code) == (403, 403)

    class TestOpen:
        # GIVEN a submission with an answer and a link
        # WHEN the tutor opens it
        # THEN the API returns the answer and the link
        async def test_shows_the_answer_and_attachments(self, client, homework, tutor, student):
            await client.post(own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student)
            submitted = await hand_in(client, homework, student, "My essay")

            response = await client.get(review_url(homework, f"/{submitted['id']}"), headers=tutor)

            assert response.status_code == 200
            assert response.json()["data"]["answer"] == "My essay"
            assert [item["url"] for item in response.json()["data"]["attachments"]] == [
                ANSWER_LINK["url"]
            ]

        # GIVEN a student with a draft
        # WHEN the tutor opens it by its id
        # THEN the API answers 404
        async def test_hides_a_draft(self, client, homework, tutor, student):
            await client.post(own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student)
            draft = (await client.get(own_url(homework), headers=student)).json()["data"]

            response = await client.get(review_url(homework, f"/{draft['id']}"), headers=tutor)

            assert response.status_code == 404

        # GIVEN a submission with a file
        # WHEN the tutor downloads the file
        # THEN the API returns a signed link
        async def test_signs_a_submitted_file(self, client, homework, tutor, student, file_storage):
            reserved = await client.post(
                own_url(homework, "/attachments/uploads"),
                json={
                    "fileName": "answer.pdf",
                    "mimeType": "application/pdf",
                    "fileSizeBytes": 2_048,
                },
                headers=student,
            )
            key = reserved.json()["data"]["key"]
            file_storage.finish_upload(key)
            file = await client.post(
                own_url(homework, "/attachments"),
                json={"kind": "FILE", "key": key, "fileName": "answer.pdf"},
                headers=student,
            )
            file_id = file.json()["data"]["id"]
            submitted = await hand_in(client, homework, student)

            response = await client.get(
                review_url(homework, f"/{submitted['id']}/attachments/{file_id}/download-url"),
                headers=tutor,
            )

            assert response.status_code == 200
            assert response.json()["data"]["url"]

        # GIVEN a submission to a homework of another tutor
        # WHEN it is opened
        # THEN the API answers 404
        async def test_hides_a_submission_from_another_tutor(
            self, client, homework, other_tutor, student
        ):
            submitted = await hand_in(client, homework, student)

            response = await client.get(
                review_url(homework, f"/{submitted['id']}"), headers=other_tutor
            )

            assert response.status_code == 404

    class TestGrade:
        # GIVEN a submission that is handed in
        # WHEN the tutor grades it with a comment
        # THEN the submission is reviewed, and the student sees the grade and the comment
        async def test_the_student_sees_the_grade_and_feedback(
            self, client, homework, tutor, student
        ):
            submitted = await hand_in(client, homework, student)

            response = await grade(
                client, homework, submitted["id"], tutor, {"grade": 9, "feedback": "Neat work"}
            )

            assert response.status_code == 200
            reviewed = response.json()["data"]
            assert (reviewed["status"], reviewed["grade"]) == ("REVIEWED", 9)
            own = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert (own["grade"], own["feedback"]) == (9, "Neat work")
            assert own["feedbackAt"] is not None

        # GIVEN a submission that is already graded
        # WHEN the tutor sends another grade and another comment
        # THEN the student sees only the new ones
        async def test_a_revised_grade_replaces_the_old_one(self, client, homework, tutor, student):
            submitted = await hand_in(client, homework, student)
            await grade(
                client, homework, submitted["id"], tutor, {"grade": 5, "feedback": "Redo 2"}
            )

            await grade(
                client, homework, submitted["id"], tutor, {"grade": 8, "feedback": "Better"}
            )

            own = (await client.get(own_url(homework), headers=student)).json()["data"]
            assert (own["grade"], own["feedback"]) == (8, "Better")

        # GIVEN a submission that is already graded
        # WHEN the student hands it in again
        # THEN the API answers 409
        async def test_a_graded_submission_is_closed_to_the_student(
            self, client, homework, tutor, student
        ):
            submitted = await hand_in(client, homework, student)
            await grade(client, homework, submitted["id"], tutor, {"grade": 6})

            response = await client.post(
                own_url(homework, "/submit"), json={"answer": "late fix"}, headers=student
            )

            assert response.status_code == 409

        # GIVEN a submission that is handed in
        # WHEN the tutor sends a grade below and above the scale
        # THEN the API answers 400 both times
        async def test_rejects_a_grade_off_the_scale(self, client, homework, tutor, student):
            submitted = await hand_in(client, homework, student)

            codes = [
                (
                    await grade(client, homework, submitted["id"], tutor, {"grade": value})
                ).status_code
                for value in (0, 11)
            ]

            assert codes == [400, 400]

        # GIVEN a student with a draft
        # WHEN the tutor grades it
        # THEN the API answers 404
        async def test_cannot_grade_a_draft(self, client, homework, tutor, student):
            await client.post(own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student)
            draft = (await client.get(own_url(homework), headers=student)).json()["data"]

            response = await grade(client, homework, draft["id"], tutor, {"grade": 7})

            assert response.status_code == 404

        # GIVEN a submission to a homework of another tutor
        # WHEN it is graded
        # THEN the API answers 404
        async def test_only_the_homeworks_tutor_can_grade(
            self, client, homework, other_tutor, student
        ):
            submitted = await hand_in(client, homework, student)

            response = await grade(client, homework, submitted["id"], other_tutor, {"grade": 7})

            assert response.status_code == 404


class TestSubmissionLock:
    @pytest.fixture
    async def homework(self, client, tutor, student) -> str:
        homework_id = await homework_of(client, tutor)
        await enrol(client, homework_id, tutor, student)
        return homework_id

    @pytest.fixture
    async def submitted(self, client, homework, student, file_storage) -> dict:
        await upload(client, homework, student, file_storage)
        return await hand_in(client, homework, student)

    # GIVEN a submission locked by a change that is not committed yet
    # WHEN the student or the tutor opens it
    # THEN the API answers without waiting for the lock
    @pytest.mark.parametrize("reader", ["student", "tutor"])
    async def test_opening_a_submission_does_not_wait_for_a_change_in_flight(
        self, client, homework, submitted, request, reader
    ):
        own = reader == "student"
        url = own_url(homework) if own else review_url(homework, f"/{submitted['id']}")

        async with get_engine().begin() as other:
            await other.execute(sa.text("SELECT id FROM homework_submission FOR UPDATE"))
            async with asyncio.timeout(5):
                response = await client.get(url, headers=request.getfixturevalue(reader))

        assert response.status_code == 200
        assert response.json()["data"]["id"] == submitted["id"]

    # GIVEN a file uploaded for a submission
    # WHEN it is attached and the storage is asked about it
    # THEN another session can lock the submission at that moment
    async def test_storage_is_asked_about_a_file_while_the_submission_is_free(
        self, client, homework, student, file_storage, interrupt
    ):
        key = (await reserve_answer(client, homework, student))["key"]
        file_storage.finish_upload(key)
        locked = []

        async def lock():
            async with get_engine().begin() as other:
                found = await other.execute(
                    sa.text("SELECT id FROM homework_submission FOR UPDATE NOWAIT")
                )
                locked.append(found.scalar_one())

        interrupt(type(file_storage), "get_object_info", lock)

        await add(client, homework, student, {"kind": "FILE", "key": key, "fileName": "a.pdf"})

        assert len(locked) == 1

    # GIVEN a student attaching one more file to a submitted homework
    # WHEN the tutor grades the submission while the storage is asked about the file
    # THEN the file is refused and the grade stays
    async def test_a_submission_graded_while_storage_is_asked_takes_no_file(
        self, client, homework, submitted, student, tutor, file_storage, interrupt
    ):
        key = (await reserve_answer(client, homework, student))["key"]
        file_storage.finish_upload(key)
        interrupt(
            type(file_storage),
            "get_object_info",
            lambda: grade(client, homework, submitted["id"], tutor, {"grade": 9}),
        )

        response = await client.post(
            own_url(homework, "/attachments"),
            json={"kind": "FILE", "key": key, "fileName": "a.pdf"},
            headers=student,
        )

        own = (await client.get(own_url(homework), headers=student)).json()["data"]
        assert response.status_code == 409
        assert (own["status"], own["grade"], len(own["attachments"])) == ("REVIEWED", 9, 1)

    # GIVEN a tutor grading a submission, not committed yet
    # WHEN the student changes that submission
    # THEN the change is refused and the grade stays
    @pytest.mark.parametrize("change", ["attach", "detach", "submit", "reserve"])
    async def test_a_change_of_the_student_waits_for_the_grade_and_is_refused(
        self, client, homework, submitted, student, tutor, overlap, change
    ):
        file_id = submitted["attachments"][0]["id"]
        method, tail, body = {
            "attach": ("POST", "/attachments", ANSWER_LINK),
            "detach": ("DELETE", f"/attachments/{file_id}", None),
            "submit": ("POST", "/submit", {"answer": "x = 5"}),
            "reserve": ("POST", "/attachments/uploads", ANSWER_UPLOAD),
        }[change]

        graded, changed = await overlap(
            lambda: grade(client, homework, submitted["id"], tutor, {"grade": 9}),
            lambda: client.request(method, own_url(homework, tail), json=body, headers=student),
        )

        own = (await client.get(own_url(homework), headers=student)).json()["data"]
        assert (graded.status_code, changed.status_code) == (200, 409)
        assert (own["status"], own["answer"], own["grade"]) == ("REVIEWED", "x = 4", 9)
        assert len(own["attachments"]) == 1

    # GIVEN a student whose new link takes the submission back to a draft, not committed yet
    # WHEN the tutor grades that submission
    # THEN there is nothing to grade and the draft stays
    async def test_a_grade_waits_for_the_change_of_the_student_and_finds_a_draft(
        self, client, homework, submitted, student, tutor, overlap
    ):
        attached, graded = await overlap(
            lambda: client.post(
                own_url(homework, "/attachments"), json=ANSWER_LINK, headers=student
            ),
            lambda: grade(client, homework, submitted["id"], tutor, {"grade": 9}),
        )

        own = (await client.get(own_url(homework), headers=student)).json()["data"]
        assert (attached.status_code, graded.status_code) == (201, 404)
        assert (own["status"], own["grade"], len(own["attachments"])) == ("DRAFT", None, 2)


def tutor_routes(homework_id, submission_id, attachment_id) -> list[tuple[str, str, dict | None]]:
    base = f"/api/v1/homeworks/{homework_id}"
    review = f"{base}/submissions/{submission_id}"
    return [
        ("POST", f"{base}/attachments/uploads", WORKSHEET_UPLOAD),
        ("POST", f"{base}/attachments", READING_LINK),
        ("POST", f"{base}/materials", {"materialId": str(uuid4())}),
        ("GET", f"{base}/attachments", None),
        ("GET", f"{base}/attachments/{attachment_id}/download-url", None),
        ("DELETE", f"{base}/attachments/{attachment_id}", None),
        ("GET", f"{base}/submissions", None),
        ("GET", review, None),
        ("PUT", f"{review}/grade", {"grade": 7}),
        ("GET", f"{review}/attachments/{attachment_id}/download-url", None),
        ("GET", base, None),
        ("PATCH", base, {"title": "Mine"}),
        ("DELETE", base, None),
    ]


def student_routes(homework_id, attachment_id) -> list[tuple[str, str, dict | None]]:
    attachments = f"/api/v1/homeworks/{homework_id}/attachments"
    own = own_url(homework_id)
    return [
        ("GET", f"/api/v1/homeworks/{homework_id}", None),
        ("GET", attachments, None),
        ("GET", f"{attachments}/{attachment_id}/download-url", None),
        ("GET", own, None),
        ("POST", f"{own}/attachments/uploads", ANSWER_UPLOAD),
        ("POST", f"{own}/attachments", ANSWER_LINK),
        ("GET", f"{own}/attachments/{attachment_id}/download-url", None),
        ("DELETE", f"{own}/attachments/{attachment_id}", None),
        ("POST", f"{own}/submit", {"answer": "x = 4"}),
    ]


async def roster_entry_of(client, tutor, student) -> str:
    student_id = (await client.get("/api/v1/users/me", headers=student)).json()["data"]["id"]
    roster = (await client.get("/api/v1/students", headers=tutor)).json()["data"]["content"]
    return next(item["id"] for item in roster if item["studentId"] == student_id)


class TestForeignIds:
    @pytest.fixture
    async def other_student(self, client) -> dict[str, str]:
        return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")

    @pytest.fixture
    async def homework(self, client, tutor, student) -> str:
        homework_id = await homework_of(client, tutor)
        await enrol(client, homework_id, tutor, student)
        return homework_id

    # GIVEN a homework with a submission that belongs to another tutor
    # WHEN every route of a tutor is called with its id and with an unknown one
    # THEN the answers are the same 404, and nothing changes
    async def test_another_tutor_reads_the_homework_exactly_like_a_missing_one(
        self, client, homework, tutor, student, other_tutor
    ):
        attachment = await add(client, homework, student, ANSWER_LINK)
        submitted = await hand_in(client, homework, student)
        missing = str(uuid4())

        answered = [
            await outcomes(
                client,
                tutor_routes(hidden, submitted["id"], attachment["id"]),
                hidden,
                other_tutor,
            )
            for hidden in (homework, missing)
        ]

        assert answered[0] == answered[1]
        assert set(answered[0].values()) == {(404, "Homework not found: <id>")}
        assert await titles(client, tutor) == [("Essay", "TODO")]
        own = (await client.get(own_url(homework), headers=student)).json()["data"]
        assert (own["status"], own["grade"]) == ("SUBMITTED_ON_TIME", None)

    # GIVEN a homework of a class that the student does not attend
    # WHEN every route of a student is called with its id and with an unknown one
    # THEN the answers are the same 404
    async def test_a_student_outside_the_workspace_reads_the_homework_like_a_missing_one(
        self, client, homework, tutor, student, other_student
    ):
        attachment = await add(client, homework, student, ANSWER_LINK)
        await enrol(client, await homework_of(client, tutor), tutor, other_student)
        missing = str(uuid4())

        answered = [
            await outcomes(client, student_routes(hidden, attachment["id"]), hidden, other_student)
            for hidden in (homework, missing)
        ]

        assert answered[0] == answered[1]
        assert set(answered[0].values()) == {(404, "Homework not found: <id>")}

    # GIVEN a student who was removed from the class of the homework
    # WHEN the student calls every route of a student
    # THEN each answer is the same 404
    async def test_a_student_who_left_the_workspace_no_longer_reaches_its_homework(
        self, client, homework, tutor, student
    ):
        workspace_id = await workspace_of(client, homework, tutor)
        entry_id = await roster_entry_of(client, tutor, student)
        removed = await client.delete(
            f"/api/v1/workspaces/{workspace_id}/students/{entry_id}", headers=tutor
        )

        answered = await outcomes(client, student_routes(homework, str(uuid4())), homework, student)

        assert removed.status_code == 204
        assert set(answered.values()) == {(404, "Homework not found: <id>")}

    # GIVEN a student whom the tutor has archived
    # WHEN the student calls every route of a student
    # THEN each answer is the same 404
    async def test_a_student_archived_by_the_tutor_no_longer_reaches_the_homework(
        self, client, homework, tutor, student
    ):
        entry_id = await roster_entry_of(client, tutor, student)
        archived = await client.patch(f"/api/v1/students/{entry_id}/archive", headers=tutor)

        answered = await outcomes(client, student_routes(homework, str(uuid4())), homework, student)

        assert archived.status_code == 204
        assert set(answered.values()) == {(404, "Homework not found: <id>")}

    # GIVEN a class that the user has no access to
    # WHEN homework is created in it or listed by its id and by an unknown one
    # THEN the answers are the same 404 for a tutor and for a student
    async def test_a_foreign_workspace_reads_like_a_missing_one_when_creating_or_listing(
        self, client, homework, tutor, student, other_tutor, other_student
    ):
        foreign = await workspace_of(client, homework, tutor)

        for hidden in (foreign, str(uuid4())):
            listing = ("GET", f"/api/v1/homeworks?workspaceId={hidden}", None)
            creation = (
                "POST",
                "/api/v1/homeworks",
                {"workspaceId": hidden, "title": "Essay", "description": "Write it"},
            )
            as_tutor = await outcomes(client, [listing, creation], hidden, other_tutor)
            as_student = await outcomes(client, [listing], hidden, other_student)

            assert set(as_tutor.values()) == {(404, "Workspace not found: <id>")}
            assert set(as_student.values()) == {(404, "Workspace not found: <id>")}

    # GIVEN a link attached to another homework of the same tutor
    # WHEN it is downloaded and detached through this homework, and so is an unknown id
    # THEN the answers are the same, and the link stays where it is
    async def test_an_attachment_of_another_homework_reads_like_a_missing_one(
        self, client, homework, tutor
    ):
        elsewhere = await homework_of(client, tutor)
        link = await client.post(attachments_url(elsewhere), json=READING_LINK, headers=tutor)
        link_id = link.json()["data"]["id"]

        for hidden in (link_id, str(uuid4())):
            path = f"{attachments_url(homework)}/{hidden}"
            table = [("GET", f"{path}/download-url", None), ("DELETE", path, None)]
            assert list((await outcomes(client, table, hidden, tutor)).values()) == [
                (404, "Homework attachment not found: <id>"),
                (204, ""),
            ]

        kept = (await client.get(attachments_url(elsewhere), headers=tutor)).json()["data"]
        assert [item["id"] for item in kept] == [link_id]

    # GIVEN a submission to another homework of the same tutor
    # WHEN it and its attachment are requested through this homework, and so are unknown ids
    # THEN the answers are the same 404 for the tutor and for the student
    async def test_a_submission_to_another_homework_reads_like_a_missing_one(
        self, client, homework, tutor, student
    ):
        elsewhere = await homework_of(client, tutor)
        await enrol(client, elsewhere, tutor, student)
        answer = await add(client, elsewhere, student, ANSWER_LINK)
        submitted = await hand_in(client, elsewhere, student)
        mine = await hand_in(client, homework, student)

        for hidden in (submitted["id"], str(uuid4())):
            path = review_url(homework, f"/{hidden}")
            table = [
                ("GET", path, None),
                ("PUT", f"{path}/grade", {"grade": 7}),
                ("GET", f"{path}/attachments/{answer['id']}/download-url", None),
            ]
            answered = await outcomes(client, table, hidden, tutor)
            assert set(answered.values()) == {(404, "Homework submission not found: <id>")}

        for hidden in (answer["id"], str(uuid4())):
            reviewed = review_url(homework, f"/{mine['id']}/attachments/{hidden}/download-url")
            own = own_url(homework, f"/attachments/{hidden}")
            as_tutor = await outcomes(client, [("GET", reviewed, None)], hidden, tutor)
            as_student = await outcomes(
                client,
                [("GET", f"{own}/download-url", None), ("DELETE", own, None)],
                hidden,
                student,
            )
            assert set(as_tutor.values()) == {(404, "Submission attachment not found: <id>")}
            assert set(as_student.values()) == {(404, "Submission attachment not found: <id>")}


class TestDeleteWorkspace:
    # GIVEN a class with a student, a material and a homework with a file, a submission and a draft
    # WHEN the tutor opens the numbers of the deletion and deletes the class
    # THEN the homework and all its files are gone, and the students and the material stay
    async def test_deletes_the_homework_and_keeps_the_students_and_the_library(
        self, client, tutor, student, file_storage, outbox_relay
    ):
        homework = await homework_of(client, tutor)
        await enrol(client, homework, tutor, student)
        classmate = await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")
        await enrol(client, homework, tutor, classmate)
        material = await material_of(client, tutor)
        url = f"/api/v1/workspaces/{await workspace_of(client, homework, tutor)}"
        await client.post(f"{url}/materials", json={"materialId": material}, headers=tutor)
        await attach_file(client, homework, tutor, file_storage)
        await upload(client, homework, student, file_storage)
        await submit(client, homework, student, "x = 4")
        await upload(client, homework, classmate, file_storage)

        counted = await client.get(f"{url}/deletion", headers=tutor)
        deleted = await client.delete(url, headers=tutor)

        assert counted.json()["data"] == {
            "blockingLessons": 0,
            "upcomingLessons": 0,
            "homeworks": 1,
            "submissions": 1,
        }
        assert deleted.status_code == 204
        homeworks = (await client.get("/api/v1/homeworks", headers=tutor)).json()["data"]
        assert homeworks["content"] == []
        roster = (await client.get("/api/v1/students", headers=tutor)).json()["data"]
        assert len(roster["content"]) == 2
        kept = await client.get(f"/api/v1/materials/{material}", headers=tutor)
        assert kept.status_code == 200
        await outbox_relay()
        folder = [key for key in file_storage.reserved if key.startswith(f"homeworks/{homework}/")]
        assert len(folder) == 3
        assert sorted(file_storage.deleted) == sorted(folder)

    # GIVEN a student of a class
    # WHEN the student opens the numbers of the deletion and deletes the class
    # THEN both answers are 403, and the class stays
    async def test_is_tutor_only(self, client, tutor, student):
        homework = await homework_of(client, tutor)
        await enrol(client, homework, tutor, student)
        url = f"/api/v1/workspaces/{await workspace_of(client, homework, tutor)}"

        counted = await client.get(f"{url}/deletion", headers=student)
        deleted = await client.delete(url, headers=student)

        assert (counted.status_code, deleted.status_code) == (403, 403)
        assert (await client.get(url, headers=tutor)).status_code == 200
