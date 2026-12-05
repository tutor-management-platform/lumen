import pytest

from .conftest import bearer, enrol, homework_of

LINK = {"kind": "LINK", "url": "https://docs.example.com/answer", "name": "My answer"}


@pytest.fixture
async def other_student(client) -> dict[str, str]:
    return await bearer(client, "mary@lumen.io", "203.0.113.23", role="STUDENT")


@pytest.fixture
async def homework(client, email_sender, tutor, student, other_student) -> str:
    homework_id = await homework_of(client, tutor)
    await enrol(client, email_sender, homework_id, tutor, student)
    await enrol(client, email_sender, homework_id, tutor, other_student)
    return homework_id


def own_url(homework_id: str, tail: str = "") -> str:
    return f"/api/homeworks/{homework_id}/submission{tail}"


def review_url(homework_id: str, tail: str = "") -> str:
    return f"/api/homeworks/{homework_id}/submissions{tail}"


async def hand_in(client, homework_id: str, headers, answer: str = "x = 4") -> dict:
    response = await client.post(
        own_url(homework_id, "/submit"), json={"answer": answer}, headers=headers
    )
    assert response.status_code == 200
    return response.json()


async def grade(client, homework_id: str, submission_id: str, headers, body: dict):
    return await client.put(
        review_url(homework_id, f"/{submission_id}/grade"), json=body, headers=headers
    )


class TestList:
    async def test_lists_every_member_with_their_submission_or_none(
        self, client, homework, tutor, student
    ):
        submitted = await hand_in(client, homework, student)

        response = await client.get(review_url(homework), headers=tutor)

        assert response.status_code == 200
        by_email = {item["email"]: item["submission"] for item in response.json()}
        assert by_email["mary@lumen.io"] is None
        assert by_email["john@lumen.io"]["id"] == submitted["id"]
        assert by_email["john@lumen.io"]["status"] == "SUBMITTED_ON_TIME"
        assert by_email["john@lumen.io"]["grade"] is None

    async def test_a_draft_counts_as_not_submitted(self, client, homework, tutor, student):
        await client.post(own_url(homework, "/attachments"), json=LINK, headers=student)

        entries = (await client.get(review_url(homework), headers=tutor)).json()

        assert [item["submission"] for item in entries] == [None, None]

    async def test_shows_the_current_grade(self, client, homework, tutor, student):
        submitted = await hand_in(client, homework, student)
        await grade(client, homework, submitted["id"], tutor, {"grade": 7})

        entries = (await client.get(review_url(homework), headers=tutor)).json()

        graded = next(item["submission"] for item in entries if item["submission"])
        assert (graded["status"], graded["grade"]) == ("REVIEWED", 7)

    async def test_hides_another_tutors_homework(self, client, homework, other_tutor):
        response = await client.get(review_url(homework), headers=other_tutor)

        assert response.status_code == 404

    async def test_rejects_a_student_caller(self, client, homework, student):
        response = await client.get(review_url(homework), headers=student)

        assert response.status_code == 403


class TestOpen:
    async def test_shows_the_answer_and_attachments(self, client, homework, tutor, student):
        await client.post(own_url(homework, "/attachments"), json=LINK, headers=student)
        submitted = await hand_in(client, homework, student, "My essay")

        response = await client.get(review_url(homework, f"/{submitted['id']}"), headers=tutor)

        assert response.status_code == 200
        assert response.json()["answer"] == "My essay"
        assert [item["url"] for item in response.json()["attachments"]] == [LINK["url"]]

    async def test_hides_a_draft(self, client, homework, tutor, student):
        await client.post(own_url(homework, "/attachments"), json=LINK, headers=student)
        draft = (await client.get(own_url(homework), headers=student)).json()

        response = await client.get(review_url(homework, f"/{draft['id']}"), headers=tutor)

        assert response.status_code == 404

    async def test_signs_a_submitted_file(self, client, homework, tutor, student, file_storage):
        reserved = await client.post(
            own_url(homework, "/attachments/uploads"),
            json={"fileName": "answer.pdf", "mimeType": "application/pdf", "fileSizeBytes": 2_048},
            headers=student,
        )
        key = reserved.json()["key"]
        file_storage.finish_upload(key)
        file = await client.post(
            own_url(homework, "/attachments"),
            json={"kind": "FILE", "key": key, "fileName": "answer.pdf"},
            headers=student,
        )
        submitted = await hand_in(client, homework, student)

        response = await client.get(
            review_url(
                homework, f"/{submitted['id']}/attachments/{file.json()['id']}/download-url"
            ),
            headers=tutor,
        )

        assert response.status_code == 200
        assert response.json()["url"]

    async def test_hides_a_submission_from_another_tutor(
        self, client, homework, other_tutor, student
    ):
        submitted = await hand_in(client, homework, student)

        response = await client.get(
            review_url(homework, f"/{submitted['id']}"), headers=other_tutor
        )

        assert response.status_code == 404


class TestGrade:
    async def test_the_student_sees_the_grade_and_feedback(self, client, homework, tutor, student):
        submitted = await hand_in(client, homework, student)

        response = await grade(
            client, homework, submitted["id"], tutor, {"grade": 9, "feedback": "Neat work"}
        )

        assert response.status_code == 200
        assert (response.json()["status"], response.json()["grade"]) == ("REVIEWED", 9)
        own = (await client.get(own_url(homework), headers=student)).json()
        assert (own["grade"], own["feedback"]) == (9, "Neat work")
        assert own["feedbackAt"] is not None

    async def test_a_revised_grade_replaces_the_old_one(self, client, homework, tutor, student):
        submitted = await hand_in(client, homework, student)
        await grade(client, homework, submitted["id"], tutor, {"grade": 5, "feedback": "Redo 2"})

        await grade(client, homework, submitted["id"], tutor, {"grade": 8, "feedback": "Better"})

        own = (await client.get(own_url(homework), headers=student)).json()
        assert (own["grade"], own["feedback"]) == (8, "Better")

    async def test_a_graded_submission_is_closed_to_the_student(
        self, client, homework, tutor, student
    ):
        submitted = await hand_in(client, homework, student)
        await grade(client, homework, submitted["id"], tutor, {"grade": 6})

        response = await client.post(
            own_url(homework, "/submit"), json={"answer": "late fix"}, headers=student
        )

        assert response.status_code == 409

    @pytest.mark.parametrize("value", [0, 11])
    async def test_rejects_a_grade_off_the_scale(self, client, homework, tutor, student, value):
        submitted = await hand_in(client, homework, student)

        response = await grade(client, homework, submitted["id"], tutor, {"grade": value})

        assert response.status_code == 400

    async def test_cannot_grade_a_draft(self, client, homework, tutor, student):
        await client.post(own_url(homework, "/attachments"), json=LINK, headers=student)
        draft = (await client.get(own_url(homework), headers=student)).json()

        response = await grade(client, homework, draft["id"], tutor, {"grade": 7})

        assert response.status_code == 404

    async def test_only_the_homeworks_tutor_can_grade(self, client, homework, other_tutor, student):
        submitted = await hand_in(client, homework, student)

        response = await grade(client, homework, submitted["id"], other_tutor, {"grade": 7})

        assert response.status_code == 404

    async def test_a_student_cannot_grade(self, client, homework, student):
        submitted = await hand_in(client, homework, student)

        response = await grade(client, homework, submitted["id"], student, {"grade": 10})

        assert response.status_code == 403
