from datetime import UTC, datetime, timedelta

import pytest

STUDENTS = {
    "ann": {"email": "ann@lumen.io", "password": "s3cret-password", "ip": "203.0.113.11"},
    "bob": {"email": "bob@lumen.io", "password": "s3cret-password", "ip": "203.0.113.12"},
    "cat": {"email": "cat@lumen.io", "password": "s3cret-password", "ip": "203.0.113.13"},
}
TUTOR_IP = "203.0.113.10"
FILE = {"fileName": "answer.pdf", "mimeType": "application/pdf", "fileSizeBytes": 2_048}


def iso(moment: datetime) -> str:
    return moment.isoformat().replace("+00:00", "Z")


async def bearer(client, email: str, password: str, ip: str) -> dict[str, str]:
    response = await client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers={"X-Forwarded-For": ip},
    )
    assert response.status_code == 204
    return {"Authorization": f"Bearer {response.cookies['access_token']}"}


@pytest.fixture
async def tutor(client, registered) -> dict[str, str]:
    return await bearer(client, registered["email"], registered["password"], TUTOR_IP)


@pytest.fixture
async def accounts(client, tutor) -> dict[str, dict]:
    accounts = {}
    for name, student in STUDENTS.items():
        await client.post(
            "/api/auth/register",
            json={
                "email": student["email"],
                "password": student["password"],
                "fullName": name.title(),
                "role": "STUDENT",
            },
            headers={"X-Forwarded-For": student["ip"]},
        )
        headers = await bearer(client, student["email"], student["password"], student["ip"])
        user_id = (await client.get("/api/users/me", headers=headers)).json()["id"]
        roster = await client.post("/api/students", json={"studentId": user_id}, headers=tutor)
        accounts[name] = {"headers": headers, "roster_id": roster.json()["id"]}
    return accounts


async def workspace_of(client, tutor, accounts, *members: str) -> str:
    workspace = (await client.post("/api/workspaces", json={"name": "Math"}, headers=tutor)).json()
    for member in members:
        await client.post(
            f"/api/workspaces/{workspace['id']}/students",
            json={"tutorStudentId": accounts[member]["roster_id"]},
            headers=tutor,
        )
    return workspace["id"]


async def homework_in(client, tutor, workspace_id: str, due: datetime | None) -> str:
    body = {"workspaceId": workspace_id, "title": "Essay", "description": "Write it"}
    if due is not None:
        body["dueDate"] = iso(due)
    response = await client.post("/api/homeworks", json=body, headers=tutor)
    assert response.status_code == 201
    return response.json()["id"]


@pytest.fixture
async def shared_workspace(client, tutor, accounts) -> str:
    return await workspace_of(client, tutor, accounts, "ann", "bob")


@pytest.fixture
async def homework(client, tutor, shared_workspace) -> str:
    return await homework_in(client, tutor, shared_workspace, datetime.now(UTC) + timedelta(days=3))


@pytest.fixture
def ann(accounts) -> dict[str, str]:
    return accounts["ann"]["headers"]


@pytest.fixture
def bob(accounts) -> dict[str, str]:
    return accounts["bob"]["headers"]


@pytest.fixture
def cat(accounts) -> dict[str, str]:
    return accounts["cat"]["headers"]


def submission_url(homework_id: str) -> str:
    return f"/api/homeworks/{homework_id}/submission"


class TestSubmit:
    async def test_submits_a_text_answer(self, client, homework, ann):
        before = datetime.now(UTC)

        response = await client.put(submission_url(homework), json={"answer": "42"}, headers=ann)

        assert response.status_code == 200
        body = response.json()
        assert body["uploads"] == []
        submission = body["submission"]
        assert submission["homeworkId"] == homework
        assert submission["answer"] == "42"
        assert submission["attachments"] == []
        assert submission["late"] is False
        assert datetime.fromisoformat(submission["submittedAt"]) >= before.replace(microsecond=0)

    async def test_hands_out_an_upload_for_each_attachment(self, client, homework, ann):
        response = await client.put(
            submission_url(homework), json={"newAttachments": [FILE]}, headers=ann
        )

        body = response.json()
        [attachment] = body["submission"]["attachments"]
        [upload] = body["uploads"]
        assert attachment["fileName"] == "answer.pdf"
        assert upload["attachmentId"] == attachment["id"]
        assert upload["url"].startswith("https://storage.test/homework-submissions/")

    async def test_records_a_submission_after_the_due_date_as_late(
        self, client, tutor, shared_workspace, ann
    ):
        overdue = await homework_in(
            client, tutor, shared_workspace, datetime.now(UTC) - timedelta(days=1)
        )

        response = await client.put(submission_url(overdue), json={"answer": "42"}, headers=ann)

        assert response.status_code == 200
        assert response.json()["submission"]["late"] is True

    async def test_rejects_an_empty_submission(self, client, homework, ann):
        response = await client.put(submission_url(homework), json={"answer": "  "}, headers=ann)

        assert response.status_code == 400

    async def test_is_for_students_only(self, client, homework, tutor):
        response = await client.put(submission_url(homework), json={"answer": "42"}, headers=tutor)

        assert response.status_code == 403


class TestResubmit:
    async def test_replaces_the_answer_and_drops_unkept_files(
        self, client, homework, ann, file_storage
    ):
        first = (
            await client.put(
                submission_url(homework),
                json={"answer": "draft", "newAttachments": [FILE, FILE]},
                headers=ann,
            )
        ).json()["submission"]
        kept = first["attachments"][0]

        response = await client.put(
            submission_url(homework),
            json={"answer": "final", "keptAttachmentIds": [kept["id"]]},
            headers=ann,
        )

        assert response.status_code == 200
        second = response.json()["submission"]
        assert second["id"] == first["id"]
        assert second["answer"] == "final"
        assert [a["id"] for a in second["attachments"]] == [kept["id"]]
        assert len(file_storage.deleted) == 1

    async def test_cannot_keep_a_file_it_never_submitted(self, client, homework, ann, bob):
        bobs = (
            await client.put(submission_url(homework), json={"newAttachments": [FILE]}, headers=bob)
        ).json()["submission"]["attachments"][0]

        response = await client.put(
            submission_url(homework),
            json={"answer": "42", "keptAttachmentIds": [bobs["id"]]},
            headers=ann,
        )

        assert response.status_code == 400


class TestRead:
    async def test_shows_the_own_submission(self, client, homework, ann):
        await client.put(submission_url(homework), json={"answer": "42"}, headers=ann)

        response = await client.get(submission_url(homework), headers=ann)

        assert response.status_code == 200
        assert response.json()["answer"] == "42"

    async def test_reports_a_homework_not_submitted_yet(self, client, homework, ann):
        assert (await client.get(submission_url(homework), headers=ann)).status_code == 404

    async def test_signs_a_download_of_an_own_file(self, client, homework, ann):
        submission = (
            await client.put(submission_url(homework), json={"newAttachments": [FILE]}, headers=ann)
        ).json()["submission"]
        attachment_id = submission["attachments"][0]["id"]

        response = await client.get(
            f"{submission_url(homework)}/attachments/{attachment_id}/download-url", headers=ann
        )

        assert response.status_code == 200
        assert response.json()["url"].startswith("https://storage.test/")


class TestOtherStudents:
    async def test_a_classmate_does_not_see_the_submission(self, client, homework, ann, bob):
        await client.put(submission_url(homework), json={"answer": "ann's"}, headers=ann)

        assert (await client.get(submission_url(homework), headers=bob)).status_code == 404

    async def test_a_classmate_cannot_download_the_files(self, client, homework, ann, bob):
        await client.put(submission_url(homework), json={"answer": "bob's"}, headers=bob)
        submission = (
            await client.put(submission_url(homework), json={"newAttachments": [FILE]}, headers=ann)
        ).json()["submission"]
        attachment_id = submission["attachments"][0]["id"]

        response = await client.get(
            f"{submission_url(homework)}/attachments/{attachment_id}/download-url", headers=bob
        )

        assert response.status_code == 404

    async def test_a_classmates_resubmission_leaves_the_own_one_alone(
        self, client, homework, ann, bob
    ):
        await client.put(submission_url(homework), json={"answer": "ann's"}, headers=ann)
        await client.put(submission_url(homework), json={"answer": "bob's"}, headers=bob)

        assert (await client.get(submission_url(homework), headers=ann)).json()["answer"] == "ann's"

    async def test_an_outsider_cannot_submit(self, client, homework, cat):
        response = await client.put(submission_url(homework), json={"answer": "42"}, headers=cat)

        assert response.status_code == 404

    async def test_an_outsider_cannot_read(self, client, homework, ann, cat):
        await client.put(submission_url(homework), json={"answer": "42"}, headers=ann)

        assert (await client.get(submission_url(homework), headers=cat)).status_code == 404

    async def test_lists_only_homework_of_own_workspaces(self, client, homework, ann, cat):
        listed = (await client.get("/api/homeworks", headers=ann)).json()["content"]
        hidden = (await client.get("/api/homeworks", headers=cat)).json()["content"]

        assert [item["id"] for item in listed] == [homework]
        assert hidden == []
