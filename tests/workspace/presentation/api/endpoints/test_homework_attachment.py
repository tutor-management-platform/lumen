import pytest

UPLOAD = {"fileName": "worksheet.pdf", "mimeType": "application/pdf", "fileSizeBytes": 2_048}
LINK = {"kind": "LINK", "url": "https://example.com/reading", "name": "Reading"}
MATERIAL = {
    "title": "Present perfect",
    "fileName": "present-perfect.pdf",
    "mimeType": "application/pdf",
    "fileSizeBytes": 24_576,
}


async def bearer(client, email: str, ip: str, role: str | None = None) -> dict[str, str]:
    credentials = {"email": email, "password": "s3cret-password"}
    if role:
        await client.post(
            "/api/auth/register",
            json=credentials | {"fullName": "Someone", "role": role},
            headers={"X-Forwarded-For": ip},
        )
    response = await client.post(
        "/api/auth/login", json=credentials, headers={"X-Forwarded-For": ip}
    )
    assert response.status_code == 204
    return {"Authorization": f"Bearer {response.cookies['access_token']}"}


@pytest.fixture
async def tutor(client) -> dict[str, str]:
    return await bearer(client, "ada@lumen.io", "203.0.113.20", role="TUTOR")


@pytest.fixture
async def other_tutor(client) -> dict[str, str]:
    return await bearer(client, "eve@lumen.io", "203.0.113.21", role="TUTOR")


@pytest.fixture
async def student(client) -> dict[str, str]:
    return await bearer(client, "john@lumen.io", "203.0.113.22", role="STUDENT")


async def homework_of(client, headers) -> str:
    workspace = (
        await client.post("/api/workspaces", json={"name": "Math"}, headers=headers)
    ).json()
    response = await client.post(
        "/api/homeworks",
        json={"workspaceId": workspace["id"], "title": "Essay", "description": "Write it"},
        headers=headers,
    )
    return response.json()["id"]


async def material_of(client, headers) -> str:
    return (await client.post("/api/materials", json=MATERIAL, headers=headers)).json()["material"][
        "id"
    ]


async def enrol(client, homework_id: str, tutor, student) -> None:
    homeworks = (await client.get("/api/homeworks", headers=tutor)).json()["content"]
    workspace_id = next(item["workspaceId"] for item in homeworks if item["id"] == homework_id)
    student_id = (await client.get("/api/users/me", headers=student)).json()["id"]
    roster = await client.post("/api/students", json={"studentId": student_id}, headers=tutor)
    tutor_student_id = (
        roster.json()["id"]
        if roster.status_code == 201
        else (await client.get("/api/students", headers=tutor)).json()["content"][0]["id"]
    )
    response = await client.post(
        f"/api/workspaces/{workspace_id}/students",
        json={"tutorStudentId": tutor_student_id},
        headers=tutor,
    )
    assert response.status_code in {200, 201, 204}


@pytest.fixture
async def homework(client, tutor) -> str:
    return await homework_of(client, tutor)


@pytest.fixture
async def material(client, tutor) -> str:
    return await material_of(client, tutor)


def url(homework_id: str, tail: str = "attachments") -> str:
    return f"/api/homeworks/{homework_id}/{tail}"


async def reserve(client, homework_id: str, headers) -> dict:
    response = await client.post(
        url(homework_id, "attachments/uploads"), json=UPLOAD, headers=headers
    )
    assert response.status_code == 201
    return response.json()


async def attach_file(client, homework_id: str, headers, file_storage) -> dict:
    upload = await reserve(client, homework_id, headers)
    file_storage.finish_upload(upload["key"])
    response = await client.post(
        url(homework_id),
        json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()


class TestUpload:
    async def test_reserves_an_upload_without_storing_anything(self, client, homework, tutor):
        upload = await reserve(client, homework, tutor)

        assert upload["key"].startswith(f"homeworks/{homework}/")
        assert upload["url"].startswith(f"https://storage.test/homeworks/{homework}/")
        assert upload["requiredHeaders"]["Content-Type"] == "application/pdf"
        assert (await client.get(url(homework), headers=tutor)).json() == []

    async def test_attaches_the_file_once_it_is_uploaded(
        self, client, homework, tutor, file_storage
    ):
        attachment = await attach_file(client, homework, tutor, file_storage)

        assert attachment["kind"] == "FILE"
        assert attachment["source"] == "UPLOAD"
        assert attachment["name"] == "worksheet.pdf"
        assert (attachment["mimeType"], attachment["fileSizeBytes"]) == ("application/pdf", 2_048)
        assert "url" not in attachment
        assert [item["id"] for item in (await client.get(url(homework), headers=tutor)).json()] == [
            attachment["id"]
        ]

    async def test_waits_for_the_upload_to_finish(self, client, homework, tutor):
        upload = await reserve(client, homework, tutor)

        response = await client.post(
            url(homework),
            json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
            headers=tutor,
        )

        assert response.status_code == 409
        assert (await client.get(url(homework), headers=tutor)).json() == []

    async def test_refuses_a_key_of_another_homework(self, client, homework, tutor, file_storage):
        other = await homework_of(client, tutor)
        upload = await reserve(client, other, tutor)
        file_storage.finish_upload(upload["key"])

        response = await client.post(
            url(homework),
            json={"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"},
            headers=tutor,
        )

        assert response.status_code == 400

    async def test_attaches_one_upload_once(self, client, homework, tutor, file_storage):
        upload = await reserve(client, homework, tutor)
        file_storage.finish_upload(upload["key"])
        body = {"kind": "FILE", "key": upload["key"], "fileName": "worksheet.pdf"}

        first = await client.post(url(homework), json=body, headers=tutor)
        again = await client.post(url(homework), json=body, headers=tutor)

        assert (first.status_code, again.status_code) == (201, 409)


class TestAttach:
    async def test_attaches_a_link_right_away(self, client, homework, tutor):
        response = await client.post(url(homework), json=LINK, headers=tutor)

        assert response.status_code == 201
        body = response.json()
        assert set(body) == {"id", "kind", "source", "name", "attachedAt", "url"}
        assert body["url"] == "https://example.com/reading"
        assert body["name"] == "Reading"

    @pytest.mark.parametrize(
        "payload",
        [
            {"kind": "LINK", "url": "ftp://example.com/a"},
            {"kind": "LINK", "url": "https://example.com/" + "a" * 2048},
            {"kind": "LINK"},
            {"kind": "FILE", "fileName": "a.pdf"},
            {"kind": "FILE", "key": "homeworks/x/y.pdf"},
            {"kind": "NOTE", "url": "https://example.com"},
        ],
    )
    async def test_rejects_an_invalid_payload(self, client, homework, tutor, payload):
        response = await client.post(url(homework), json=payload, headers=tutor)

        assert response.status_code == 400

    async def test_attaches_a_library_material_once(self, client, homework, material, tutor):
        first = await client.post(
            url(homework, "materials"), json={"materialId": material}, headers=tutor
        )
        again = await client.post(
            url(homework, "materials"), json={"materialId": material}, headers=tutor
        )

        assert first.status_code == 201
        assert first.json()["source"] == "LIBRARY"
        assert first.json()["name"] == "Present perfect"
        assert again.status_code == 409


class TestList:
    async def test_merges_uploads_and_library_items_in_attach_order(
        self, client, homework, material, tutor, file_storage
    ):
        await client.post(url(homework), json=LINK, headers=tutor)
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)
        await attach_file(client, homework, tutor, file_storage)

        response = await client.get(url(homework), headers=tutor)

        assert response.status_code == 200
        assert [(item["kind"], item["source"]) for item in response.json()] == [
            ("LINK", "UPLOAD"),
            ("FILE", "LIBRARY"),
            ("FILE", "UPLOAD"),
        ]


class TestDownload:
    async def test_signs_a_one_off_file(self, client, homework, tutor, file_storage):
        attachment = await attach_file(client, homework, tutor, file_storage)

        response = await client.get(
            f"{url(homework)}/{attachment['id']}/download-url", headers=tutor
        )

        assert response.status_code == 200
        assert response.json()["url"].startswith("https://storage.test/")

    async def test_signs_a_library_material(self, client, homework, material, tutor):
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)

        response = await client.get(f"{url(homework)}/{material}/download-url", headers=tutor)

        assert response.status_code == 200

    async def test_has_nothing_to_download_for_a_link(self, client, homework, tutor):
        link = (await client.post(url(homework), json=LINK, headers=tutor)).json()

        response = await client.get(f"{url(homework)}/{link['id']}/download-url", headers=tutor)

        assert response.status_code == 400


class TestDetach:
    async def test_removes_a_one_off_file_and_its_object(
        self, client, homework, tutor, file_storage
    ):
        attachment = await attach_file(client, homework, tutor, file_storage)

        response = await client.delete(f"{url(homework)}/{attachment['id']}", headers=tutor)

        assert response.status_code == 204
        assert (await client.get(url(homework), headers=tutor)).json() == []
        assert file_storage.deleted == list(file_storage.reserved)

    async def test_unlinks_a_library_material_and_keeps_it(
        self, client, homework, material, tutor, file_storage
    ):
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)

        response = await client.delete(f"{url(homework)}/{material}", headers=tutor)

        assert response.status_code == 204
        assert (await client.get(url(homework), headers=tutor)).json() == []
        assert (await client.get(f"/api/materials/{material}", headers=tutor)).status_code == 200
        assert file_storage.deleted == []

    async def test_is_idempotent(self, client, homework, material, tutor):
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)

        first = await client.delete(f"{url(homework)}/{material}", headers=tutor)
        second = await client.delete(f"{url(homework)}/{material}", headers=tutor)

        assert (first.status_code, second.status_code) == (204, 204)


class TestDeleteHomework:
    async def test_removes_the_attachments_and_their_objects(
        self, client, homework, material, tutor, file_storage
    ):
        await attach_file(client, homework, tutor, file_storage)
        stray = await reserve(client, homework, tutor)
        file_storage.finish_upload(stray["key"])
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)

        response = await client.delete(f"/api/homeworks/{homework}", headers=tutor)

        assert response.status_code == 204
        assert sorted(file_storage.deleted) == sorted(
            key for key in file_storage.reserved if key.startswith(f"homeworks/{homework}/")
        )
        assert (await client.get(f"/api/materials/{material}", headers=tutor)).status_code == 200


class TestScoping:
    async def test_another_tutor_cannot_see_the_homework(self, client, homework, other_tutor):
        requests = [
            client.get(url(homework), headers=other_tutor),
            client.post(url(homework), json=LINK, headers=other_tutor),
            client.post(url(homework, "attachments/uploads"), json=UPLOAD, headers=other_tutor),
        ]
        for request in requests:
            assert (await request).status_code == 404

    async def test_another_tutor_cannot_detach_or_download(
        self, client, homework, tutor, other_tutor, file_storage
    ):
        attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]

        download = await client.get(
            f"{url(homework)}/{attachment_id}/download-url", headers=other_tutor
        )
        detach = await client.delete(f"{url(homework)}/{attachment_id}", headers=other_tutor)

        assert (download.status_code, detach.status_code) == (404, 404)
        assert file_storage.deleted == []
        assert len((await client.get(url(homework), headers=tutor)).json()) == 1

    async def test_cannot_attach_another_tutors_material(
        self, client, homework, tutor, other_tutor
    ):
        foreign = await material_of(client, other_tutor)

        response = await client.post(
            url(homework, "materials"), json={"materialId": foreign}, headers=tutor
        )

        assert response.status_code == 404

    async def test_cannot_download_another_tutors_material_by_its_id(
        self, client, homework, tutor, other_tutor
    ):
        foreign = await material_of(client, other_tutor)

        response = await client.get(f"{url(homework)}/{foreign}/download-url", headers=tutor)

        assert response.status_code == 404

    async def test_a_student_outside_the_workspace_cannot_see_the_attachments(
        self, client, homework, tutor, student, file_storage
    ):
        attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]

        listing = await client.get(url(homework), headers=student)
        download = await client.get(
            f"{url(homework)}/{attachment_id}/download-url", headers=student
        )

        assert (listing.status_code, download.status_code) == (404, 404)

    async def test_students_cannot_change_the_attachments(self, client, homework, tutor, student):
        await enrol(client, homework, tutor, student)

        assert (await client.post(url(homework), json=LINK, headers=student)).status_code == 403
        assert (
            await client.post(url(homework, "attachments/uploads"), json=UPLOAD, headers=student)
        ).status_code == 403


class TestStudentReading:
    async def test_a_member_lists_the_same_attachments_as_the_tutor(
        self, client, homework, material, tutor, student, file_storage
    ):
        await attach_file(client, homework, tutor, file_storage)
        await client.post(url(homework), json=LINK, headers=tutor)
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)
        await enrol(client, homework, tutor, student)

        listing = await client.get(url(homework), headers=student)

        assert listing.status_code == 200
        assert listing.json() == (await client.get(url(homework), headers=tutor)).json()
        assert [item["source"] for item in listing.json()] == ["UPLOAD", "UPLOAD", "LIBRARY"]

    async def test_a_member_downloads_a_file_and_a_library_material(
        self, client, homework, material, tutor, student, file_storage
    ):
        attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]
        await client.post(url(homework, "materials"), json={"materialId": material}, headers=tutor)
        await enrol(client, homework, tutor, student)

        upload = await client.get(f"{url(homework)}/{attachment_id}/download-url", headers=student)
        library = await client.get(f"{url(homework)}/{material}/download-url", headers=student)

        assert (upload.status_code, library.status_code) == (200, 200)
        assert upload.json()["url"].startswith(f"https://storage.test/homeworks/{homework}/")

    async def test_a_member_of_another_workspace_of_the_tutor_cannot_see_them(
        self, client, homework, tutor, student, file_storage
    ):
        attachment_id = (await attach_file(client, homework, tutor, file_storage))["id"]
        await enrol(client, await homework_of(client, tutor), tutor, student)

        listing = await client.get(url(homework), headers=student)
        download = await client.get(
            f"{url(homework)}/{attachment_id}/download-url", headers=student
        )

        assert (listing.status_code, download.status_code) == (404, 404)
