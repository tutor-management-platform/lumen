import pytest

from .conftest import bearer, enrol, homework_of

FILE = {
    "kind": "FILE",
    "fileName": "answer.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 2_048,
}
LINK = {"kind": "LINK", "url": "https://docs.example.com/answer", "name": "My answer"}


@pytest.fixture
async def other_student(client) -> dict[str, str]:
    return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")


@pytest.fixture
async def homework(client, tutor, student) -> str:
    homework_id = await homework_of(client, tutor)
    await enrol(client, homework_id, tutor, student)
    return homework_id


def url(homework_id: str, tail: str = "") -> str:
    return f"/api/homeworks/{homework_id}/submission{tail}"


async def add(client, homework_id: str, headers, body: dict) -> dict:
    response = await client.post(url(homework_id, "/attachments"), json=body, headers=headers)
    assert response.status_code == 201
    return response.json()


class TestAttachments:
    async def test_a_file_lands_under_the_submission_with_an_upload(
        self, client, homework, student
    ):
        added = await add(client, homework, student, FILE)

        submission = (await client.get(url(homework), headers=student)).json()
        key = added["upload"]["key"]
        assert key.startswith(f"homeworks/{homework}/submissions/{submission['id']}/")
        assert key.endswith(".pdf")
        assert added["attachment"]["kind"] == "FILE"
        assert added["attachment"]["name"] == "answer.pdf"
        assert submission["status"] == "DRAFT"
        assert submission["attachments"] == [added["attachment"]]

    async def test_a_link_needs_no_upload(self, client, homework, student):
        added = await add(client, homework, student, LINK)

        assert added["upload"] is None
        assert added["attachment"]["url"] == LINK["url"]

    async def test_files_and_links_share_one_submission(self, client, homework, student):
        await add(client, homework, student, FILE)
        await add(client, homework, student, LINK)

        submission = (await client.get(url(homework), headers=student)).json()
        assert [item["kind"] for item in submission["attachments"]] == ["FILE", "LINK"]

    async def test_rejects_a_link_that_is_not_a_web_address(self, client, homework, student):
        response = await client.post(
            url(homework, "/attachments"),
            json=LINK | {"url": "javascript:alert(1)"},
            headers=student,
        )

        assert response.status_code in {400, 422}

    async def test_removes_a_file_and_its_object(self, client, homework, student, file_storage):
        added = await add(client, homework, student, FILE)

        response = await client.delete(
            url(homework, f"/attachments/{added['attachment']['id']}"), headers=student
        )

        assert response.status_code == 204
        assert file_storage.deleted == [added["upload"]["key"]]
        assert (await client.get(url(homework), headers=student)).json()["attachments"] == []

    async def test_signs_the_students_own_file(self, client, homework, student):
        added = await add(client, homework, student, FILE)

        response = await client.get(
            url(homework, f"/attachments/{added['attachment']['id']}/download-url"),
            headers=student,
        )

        assert response.status_code == 200
        assert response.json()["url"].startswith(f"https://storage.test/{added['upload']['key']}")

    async def test_nothing_is_there_before_the_first_action(self, client, homework, student):
        assert (await client.get(url(homework), headers=student)).status_code == 404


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
            url(homework, "/attachments"), json=FILE, headers=other_student
        )

        assert response.status_code == 404

    async def test_a_student_of_another_workspace_of_the_tutor_cannot_reach_it(
        self, client, tutor, student, other_student
    ):
        homework = await homework_of(client, tutor)
        await enrol(client, homework, tutor, student)
        await enrol(client, await homework_of(client, tutor), tutor, other_student)

        response = await client.post(
            url(homework, "/attachments"), json=LINK, headers=other_student
        )

        assert response.status_code == 404

    async def test_classmates_never_see_each_others_submission(
        self, client, homework, tutor, student, other_student, file_storage
    ):
        await enrol(client, homework, tutor, other_student)
        mine = await add(client, homework, student, FILE)
        attachment_id = mine["attachment"]["id"]

        theirs = await client.get(url(homework), headers=other_student)
        download = await client.get(
            url(homework, f"/attachments/{attachment_id}/download-url"), headers=other_student
        )
        removal = await client.delete(
            url(homework, f"/attachments/{attachment_id}"), headers=other_student
        )

        assert (theirs.status_code, download.status_code, removal.status_code) == (404, 404, 404)
        assert file_storage.deleted == []
        own = (await client.get(url(homework), headers=student)).json()
        assert [item["id"] for item in own["attachments"]] == [attachment_id]

    async def test_a_classmates_own_submission_stays_separate(
        self, client, homework, tutor, student, other_student
    ):
        await enrol(client, homework, tutor, other_student)
        await add(client, homework, student, FILE)
        await add(client, homework, other_student, LINK)

        mine = (await client.get(url(homework), headers=student)).json()
        theirs = (await client.get(url(homework), headers=other_student)).json()

        assert mine["id"] != theirs["id"]
        assert [item["kind"] for item in mine["attachments"]] == ["FILE"]
        assert [item["kind"] for item in theirs["attachments"]] == ["LINK"]
