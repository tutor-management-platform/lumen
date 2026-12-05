import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from .conftest import bearer, enrol, homework_of

UPLOAD = {"fileName": "answer.pdf", "mimeType": "application/pdf", "fileSizeBytes": 2_048}
LINK = {"kind": "LINK", "url": "https://docs.example.com/answer", "name": "My answer"}


@pytest.fixture
async def other_student(client) -> dict[str, str]:
    return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")


@pytest.fixture
async def homework(client, tutor, student, email_sender) -> str:
    homework_id = await homework_of(client, tutor)
    await enrol(client, email_sender, homework_id, tutor, student)
    return homework_id


async def submit(client, homework_id: str, headers, answer: str | None = None):
    return await client.post(url(homework_id, "/submit"), json={"answer": answer}, headers=headers)


def url(homework_id: str, tail: str = "") -> str:
    return f"/api/homeworks/{homework_id}/submission{tail}"


async def add(client, homework_id: str, headers, body: dict) -> dict:
    response = await client.post(url(homework_id, "/attachments"), json=body, headers=headers)
    assert response.status_code == 201
    return response.json()


async def reserve(client, homework_id: str, headers) -> dict:
    response = await client.post(
        url(homework_id, "/attachments/uploads"), json=UPLOAD, headers=headers
    )
    assert response.status_code == 201
    return response.json()


async def upload(client, homework_id: str, headers, file_storage) -> dict:
    key = (await reserve(client, homework_id, headers))["key"]
    file_storage.finish_upload(key)
    return await add(
        client, homework_id, headers, {"kind": "FILE", "key": key, "fileName": "answer.pdf"}
    )


async def workspace_of(client, homework_id: str, tutor) -> str:
    homeworks = (await client.get("/api/homeworks", headers=tutor)).json()["content"]
    return next(item["workspaceId"] for item in homeworks if item["id"] == homework_id)


class TestAttachments:
    async def test_a_file_is_reserved_under_the_submission_and_attached_once_uploaded(
        self, client, homework, student, file_storage
    ):
        reserved = await reserve(client, homework, student)
        submission = (await client.get(url(homework), headers=student)).json()
        assert reserved["key"].startswith(f"homeworks/{homework}/submissions/{submission['id']}/")
        assert reserved["key"].endswith(".pdf")
        assert submission["attachments"] == []

        file_storage.finish_upload(reserved["key"])
        attachment = await add(
            client, homework, student, {"kind": "FILE", "key": reserved["key"], "fileName": "a.pdf"}
        )

        assert (attachment["kind"], attachment["name"]) == ("FILE", "a.pdf")
        assert attachment["fileSizeBytes"] == 2_048
        submission = (await client.get(url(homework), headers=student)).json()
        assert submission["status"] == "DRAFT"
        assert submission["attachments"] == [attachment]

    async def test_a_file_that_is_not_uploaded_leaves_no_attachment(
        self, client, homework, student
    ):
        key = (await reserve(client, homework, student))["key"]

        response = await client.post(
            url(homework, "/attachments"),
            json={"kind": "FILE", "key": key, "fileName": "answer.pdf"},
            headers=student,
        )

        assert response.status_code == 409
        assert (await client.get(url(homework), headers=student)).json()["attachments"] == []

    async def test_a_link_needs_no_upload(self, client, homework, student):
        attachment = await add(client, homework, student, LINK)

        assert attachment["url"] == LINK["url"]

    async def test_files_and_links_share_one_submission(
        self, client, homework, student, file_storage
    ):
        await upload(client, homework, student, file_storage)
        await add(client, homework, student, LINK)

        submission = (await client.get(url(homework), headers=student)).json()
        assert [item["kind"] for item in submission["attachments"]] == ["FILE", "LINK"]

    async def test_parallel_first_attachments_open_one_submission(self, client, homework, student):
        responses = await asyncio.gather(
            *(
                client.post(url(homework, "/attachments"), json=LINK, headers=student)
                for _ in range(3)
            )
        )

        assert [response.status_code for response in responses] == [201, 201, 201]
        submission = (await client.get(url(homework), headers=student)).json()
        assert len(submission["attachments"]) == 3

    async def test_rejects_a_link_that_is_not_a_web_address(self, client, homework, student):
        response = await client.post(
            url(homework, "/attachments"),
            json=LINK | {"url": "javascript:alert(1)"},
            headers=student,
        )

        assert response.status_code == 400

    async def test_removes_a_file_and_its_object(self, client, homework, student, file_storage):
        attachment = await upload(client, homework, student, file_storage)

        response = await client.delete(
            url(homework, f"/attachments/{attachment['id']}"), headers=student
        )

        assert response.status_code == 204
        assert len(file_storage.deleted) == 1
        assert (await client.get(url(homework), headers=student)).json()["attachments"] == []

    async def test_signs_the_students_own_file(self, client, homework, student, file_storage):
        attachment = await upload(client, homework, student, file_storage)

        response = await client.get(
            url(homework, f"/attachments/{attachment['id']}/download-url"), headers=student
        )

        assert response.status_code == 200
        assert response.json()["url"].startswith(f"https://storage.test/homeworks/{homework}/")

    async def test_nothing_is_there_before_the_first_action(self, client, homework, student):
        response = await client.get(url(homework), headers=student)

        assert response.status_code == 200
        assert response.json() is None


class TestSubmit:
    async def test_an_answer_alone_is_accepted_on_time(self, client, tutor, student, email_sender):
        homework = await homework_of(client, tutor, due=datetime.now(UTC) + timedelta(days=1))
        await enrol(client, email_sender, homework, tutor, student)

        response = await submit(client, homework, student, "x = 4")

        assert response.status_code == 200
        body = response.json()
        assert (body["status"], body["answer"]) == ("SUBMITTED_ON_TIME", "x = 4")
        assert body["submittedAt"] is not None

    async def test_after_the_due_date_it_is_recorded_as_late(
        self, client, tutor, student, file_storage, email_sender
    ):
        homework = await homework_of(client, tutor, due=datetime.now(UTC) - timedelta(hours=1))
        await enrol(client, email_sender, homework, tutor, student)
        await upload(client, homework, student, file_storage)

        response = await submit(client, homework, student)

        assert response.status_code == 200
        assert response.json()["status"] == "SUBMITTED_LATE"

    async def test_without_a_due_date_it_is_on_time(self, client, homework, student):
        await add(client, homework, student, LINK)

        assert (await submit(client, homework, student)).json()["status"] == "SUBMITTED_ON_TIME"

    async def test_needs_an_answer_or_an_attachment(self, client, homework, student):
        response = await submit(client, homework, student, "   ")

        assert response.status_code == 400
        assert (await client.get(url(homework), headers=student)).json() is None

    async def test_stays_editable_and_a_resubmit_replaces_the_answer(
        self, client, homework, student
    ):
        await submit(client, homework, student, "first")
        await add(client, homework, student, LINK)

        response = await submit(client, homework, student, "second")

        body = response.json()
        assert body["answer"] == "second"
        assert [item["kind"] for item in body["attachments"]] == ["LINK"]

    async def test_a_change_after_submitting_takes_it_back_to_draft(
        self, client, homework, student
    ):
        await submit(client, homework, student, "done")

        await add(client, homework, student, LINK)

        body = (await client.get(url(homework), headers=student)).json()
        assert (body["status"], body["submittedAt"]) == ("DRAFT", None)

    async def test_a_classmate_cannot_submit_for_the_student(
        self, client, homework, tutor, student, other_student, email_sender
    ):
        await enrol(client, email_sender, homework, tutor, other_student)
        await submit(client, homework, student, "mine")

        await submit(client, homework, other_student, "theirs")

        assert (await client.get(url(homework), headers=student)).json()["answer"] == "mine"

    async def test_a_student_outside_the_workspace_cannot_submit(
        self, client, homework, other_student
    ):
        assert (await submit(client, homework, other_student, "x")).status_code == 404

    async def test_tutors_cannot_submit(self, client, homework, tutor):
        assert (await submit(client, homework, tutor, "x")).status_code == 403


class TestScoping:
    async def test_tutors_are_refused(self, client, homework, tutor):
        assert (await client.get(url(homework), headers=tutor)).status_code == 403
        assert (
            await client.post(url(homework, "/attachments"), json=LINK, headers=tutor)
        ).status_code == 403

    async def test_a_student_outside_the_workspace_cannot_start_a_submission(
        self, client, homework, other_student
    ):
        response = await client.post(
            url(homework, "/attachments/uploads"), json=UPLOAD, headers=other_student
        )

        assert response.status_code == 404

    async def test_a_student_of_another_workspace_of_the_tutor_cannot_reach_it(
        self, client, tutor, student, other_student, email_sender
    ):
        homework = await homework_of(client, tutor)
        await enrol(client, email_sender, homework, tutor, student)
        await enrol(client, email_sender, await homework_of(client, tutor), tutor, other_student)

        response = await client.post(
            url(homework, "/attachments"), json=LINK, headers=other_student
        )

        assert response.status_code == 404

    async def test_classmates_never_see_each_others_submission(
        self, client, homework, tutor, student, other_student, file_storage, email_sender
    ):
        await enrol(client, email_sender, homework, tutor, other_student)
        attachment_id = (await upload(client, homework, student, file_storage))["id"]

        theirs = await client.get(url(homework), headers=other_student)
        download = await client.get(
            url(homework, f"/attachments/{attachment_id}/download-url"), headers=other_student
        )
        removal = await client.delete(
            url(homework, f"/attachments/{attachment_id}"), headers=other_student
        )

        assert theirs.json() is None
        assert (download.status_code, removal.status_code) == (404, 404)
        assert file_storage.deleted == []
        own = (await client.get(url(homework), headers=student)).json()
        assert [item["id"] for item in own["attachments"]] == [attachment_id]

    async def test_a_classmates_own_submission_stays_separate(
        self, client, homework, tutor, student, other_student, file_storage, email_sender
    ):
        await enrol(client, email_sender, homework, tutor, other_student)
        await upload(client, homework, student, file_storage)
        await add(client, homework, other_student, LINK)

        mine = (await client.get(url(homework), headers=student)).json()
        theirs = (await client.get(url(homework), headers=other_student)).json()

        assert mine["id"] != theirs["id"]
        assert [item["kind"] for item in mine["attachments"]] == ["FILE"]
        assert [item["kind"] for item in theirs["attachments"]] == ["LINK"]


class TestArchivedWorkspace:
    async def test_a_student_reads_but_no_longer_changes_their_submission(
        self, client, homework, tutor, student
    ):
        await add(client, homework, student, LINK)
        await client.patch(
            f"/api/workspaces/{await workspace_of(client, homework, tutor)}/archive", headers=tutor
        )

        reserved = await client.post(
            url(homework, "/attachments/uploads"), json=UPLOAD, headers=student
        )
        added = await client.post(url(homework, "/attachments"), json=LINK, headers=student)
        submitted = await submit(client, homework, student, "x")

        assert (reserved.status_code, added.status_code, submitted.status_code) == (409, 409, 409)
        body = (await client.get(url(homework), headers=student)).json()
        assert (body["status"], len(body["attachments"])) == ("DRAFT", 1)


class TestLeavingTheWorkspace:
    async def test_a_student_with_submitted_work_cannot_be_removed(
        self, client, homework, tutor, student
    ):
        await submit(client, homework, student, "x = 4")
        workspace_id = await workspace_of(client, homework, tutor)
        student_id = (await client.get("/api/users/me", headers=student)).json()["id"]
        roster = (await client.get("/api/students", headers=tutor)).json()["content"]
        tutor_student_id = next(item["id"] for item in roster if item["studentId"] == student_id)

        response = await client.delete(
            f"/api/workspaces/{workspace_id}/students/{tutor_student_id}", headers=tutor
        )

        assert response.status_code == 409
        assert (await client.get(url(homework), headers=student)).json()["answer"] == "x = 4"
