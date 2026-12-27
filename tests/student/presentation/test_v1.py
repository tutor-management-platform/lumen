from uuid import uuid4

import pytest
import sqlalchemy as sa

ROUTES = [
    ("GET", "/api/v1/students/{id}"),
    ("PATCH", "/api/v1/students/{id}"),
    ("PATCH", "/api/v1/students/{id}/archive"),
    ("PATCH", "/api/v1/students/{id}/activate"),
]
TUTOR = {"email": "ada@lumen.io", "password": "s3cret-password"}


async def invite(client, email: str = "john@lumen.io", headers=None):
    return await client.post("/api/v1/students/invitations", json={"email": email}, headers=headers)


async def pending(client) -> list[dict]:
    return (await client.get("/api/v1/students/invitations")).json()["data"]["content"]


@pytest.fixture
async def invited(client, student_account, email_sender) -> str:
    await invite(client)
    await email_sender.deliver()
    return email_sender.token_for("john@lumen.io")


@pytest.fixture
async def student_headers(
    student_account, student_credentials, sign_in_elsewhere
) -> dict[str, str]:
    return await sign_in_elsewhere(student_credentials)


class TestAddStudent:
    # GIVEN a registered student
    # WHEN the tutor adds the student directly, without an invitation
    # THEN the API answers 405
    async def test_adding_a_student_directly_is_gone(self, client, student_account):
        response = await client.post("/api/v1/students", json={"studentId": student_account})

        assert response.status_code == 405

    # GIVEN a student who accepted an invitation
    # WHEN the API returns the new roster entry
    # THEN its times are in UTC
    async def test_an_accepted_invitation_serialises_the_timestamps_as_utc(self, roster_entry):
        assert roster_entry["createdAt"].endswith("Z")
        assert roster_entry["updatedAt"].endswith("Z")


class TestGetStudents:
    # GIVEN a tutor with one student
    # WHEN the tutor lists the students
    # THEN the API returns the first page with this student and the default page size
    async def test_returns_a_page(self, client, roster_entry):
        response = await client.get("/api/v1/students")

        body = response.json()["data"]
        assert response.status_code == 200
        assert {key: body[key] for key in ("totalElements", "totalPages", "page", "size")} == {
            "totalElements": 1,
            "totalPages": 1,
            "page": 0,
            "size": 20,
        }
        assert [entry["id"] for entry in body["content"]] == [roster_entry["id"]]

    # GIVEN a tutor with one active student
    # WHEN the tutor filters the students by status in different letter cases
    # THEN the student is found by "active" in any case and not found by "archived"
    async def test_filters_by_status_in_any_casing(self, client, roster_entry):
        pages = {
            value: await client.get("/api/v1/students", params={"status": value})
            for value in ("ACTIVE", "active", "Active", "ARCHIVED")
        }
        totals = {value: page.json()["data"]["totalElements"] for value, page in pages.items()}

        assert totals == {"ACTIVE": 1, "active": 1, "Active": 1, "ARCHIVED": 0}

    # GIVEN a signed-in tutor
    # WHEN the tutor filters the students by an unknown status
    # THEN the API answers 400
    async def test_rejects_an_unknown_status(self, client, signed_in):
        assert (await client.get("/api/v1/students", params={"status": "GONE"})).status_code == 400

    # GIVEN a tutor with one student
    # WHEN the tutor asks for the second page with one student per page
    # THEN the page is empty, and the total is still one
    async def test_honours_the_page_size(self, client, roster_entry):
        body = (await client.get("/api/v1/students", params={"page": 1, "size": 1})).json()["data"]

        assert body["content"] == []
        assert body["totalElements"] == 1


class TestGetStudent:
    # GIVEN a student in the roster of the tutor
    # WHEN the tutor opens the entry
    # THEN the API returns this entry
    async def test_returns_the_entry(self, client, roster_entry):
        response = await client.get(f"/api/v1/students/{roster_entry['id']}")

        assert response.status_code == 200
        assert response.json()["data"]["id"] == roster_entry["id"]


class TestTenantIsolation:
    # GIVEN an id that belongs to no entry
    # WHEN the tutor requests every student route with it
    # THEN the API answers 404 each time
    async def test_unknown_ids_answer_404(self, client, signed_in):
        statuses = {
            f"{method} {url}": (
                await client.request(method, url.format(id=uuid4()), json={})
            ).status_code
            for method, url in ROUTES
        }

        assert statuses == {f"{method} {url}": 404 for method, url in ROUTES}

    # GIVEN a student in the roster of the tutor
    # WHEN another tutor requests every student route with the id of the entry
    # THEN the API answers 404 each time, and the entry stays active
    async def test_another_tutors_entry_answers_404_and_stays_unchanged(
        self, client, signed_in, roster_entry
    ):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"}
        )
        await client.post("/api/v1/auth/login", json=other)

        statuses = {
            f"{method} {url}": (
                await client.request(method, url.format(id=roster_entry["id"]), json={})
            ).status_code
            for method, url in ROUTES
        }
        await client.post("/api/v1/auth/login", json=signed_in)
        stored = (await client.get(f"/api/v1/students/{roster_entry['id']}")).json()["data"]

        assert statuses == {f"{method} {url}": 404 for method, url in ROUTES}
        assert stored["status"] == "ACTIVE"


class TestUpdateStudent:
    # GIVEN a student in the roster of the tutor
    # WHEN the tutor sends notes and a price with its currency
    # THEN all three are returned when the entry is opened again
    async def test_writes_the_notes_and_price(self, client, roster_entry):
        response = await client.patch(
            f"/api/v1/students/{roster_entry['id']}",
            json={"notes": "Prefers evenings", "customLessonPrice": "120.00", "currency": "PLN"},
        )

        assert response.status_code == 204
        body = (await client.get(f"/api/v1/students/{roster_entry['id']}")).json()["data"]
        assert body["notes"] == "Prefers evenings"
        assert body["customLessonPrice"] == "120.00"
        assert body["currency"] == "PLN"

    # GIVEN a student with notes and a price of their own
    # WHEN the tutor sends some of the fields, with a value, empty or as null
    # THEN these fields are written or cleared, and the others keep their value
    @pytest.mark.parametrize(
        ("payload", "expected"),
        [
            ({}, ("Prefers evenings", "120.00", "PLN")),
            ({"notes": "Prefers mornings"}, ("Prefers mornings", "120.00", "PLN")),
            ({"notes": ""}, ("", "120.00", "PLN")),
            ({"notes": None}, (None, "120.00", "PLN")),
            (
                {"customLessonPrice": "0.00", "currency": "PLN"},
                ("Prefers evenings", "0.00", "PLN"),
            ),
            ({"customLessonPrice": None, "currency": None}, ("Prefers evenings", None, None)),
        ],
        ids=["nothing", "notes", "empty-notes", "notes-as-null", "zero-price", "price-as-null"],
    )
    async def test_changes_only_the_fields_sent(self, client, roster_entry, payload, expected):
        await client.patch(
            f"/api/v1/students/{roster_entry['id']}",
            json={"notes": "Prefers evenings", "customLessonPrice": "120.00", "currency": "PLN"},
        )

        response = await client.patch(f"/api/v1/students/{roster_entry['id']}", json=payload)

        assert response.status_code == 204
        body = (await client.get(f"/api/v1/students/{roster_entry['id']}")).json()["data"]
        assert (body["notes"], body["customLessonPrice"], body["currency"]) == expected

    # GIVEN a student of the tutor
    # WHEN the tutor sends the price or the currency without the other, with a value or as null
    # THEN the API answers 400
    @pytest.mark.parametrize(
        "payload",
        [
            {"customLessonPrice": "120.00"},
            {"currency": "PLN"},
            {"customLessonPrice": None},
            {"currency": None},
        ],
        ids=[
            "price-without-currency",
            "currency-without-price",
            "null-price-without-currency",
            "null-currency-without-price",
        ],
    )
    async def test_rejects_half_a_price(self, client, roster_entry, payload):
        response = await client.patch(f"/api/v1/students/{roster_entry['id']}", json=payload)

        assert response.status_code == 400


class TestArchiveAndActivate:
    # GIVEN an active student in the roster of the tutor
    # WHEN the tutor archives the student twice and then activates the student twice
    # THEN the first request of each kind changes the status, and the second answers 409
    async def test_archives_and_reactivates_the_entry(self, client, roster_entry):
        url = f"/api/v1/students/{roster_entry['id']}"

        archived = await client.patch(f"{url}/archive")
        archived_status = (await client.get(url)).json()["data"]["status"]
        archived_twice = await client.patch(f"{url}/archive")
        activated = await client.patch(f"{url}/activate")
        active_status = (await client.get(url)).json()["data"]["status"]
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


class TestInvite:
    # GIVEN a registered student who is not in the roster
    # WHEN the tutor invites the student
    # THEN the API answers 202 at once, and one email is sent later by the outbox
    async def test_inviting_answers_202_and_queues_one_email(
        self, client, student_account, email_sender
    ):
        response = await invite(client)

        assert response.status_code == 202
        assert response.json()["data"]["email"] == "john@lumen.io"
        assert response.json()["data"]["lastSentAt"] is None
        assert email_sender.messages == []

        await email_sender.deliver()

        assert [message.to for message in email_sender.messages] == ["john@lumen.io"]
        listed = await pending(client)
        assert len(listed) == 1
        assert listed[0]["lastSentAt"] is not None
        assert listed[0]["sendFailedAt"] is None
        assert listed[0]["expired"] is False

    # GIVEN an address that has no account or belongs to a tutor
    # WHEN the tutor invites it
    # THEN the API answers 202 and sends the email, as for a student
    @pytest.mark.parametrize(
        "email", ["nobody@lumen.io", "ada@lumen.io"], ids=["unknown-address", "tutor-address"]
    )
    async def test_inviting_an_address_without_a_student_answers_the_same(
        self, client, signed_in, email_sender, email
    ):
        response = await invite(client, email)
        await email_sender.deliver()

        assert response.status_code == 202
        assert [message.to for message in email_sender.messages] == [email]

    # GIVEN an email service that fails
    # WHEN the tutor invites a student and the first attempt to send fails
    # THEN the invitation is marked neither as sent nor as failed, because attempts are left
    async def test_a_failed_send_keeps_the_invitation_sending(
        self, client, student_account, email_sender
    ):
        email_sender.fail = True

        response = await invite(client)
        await email_sender.deliver()

        assert response.status_code == 202
        listed = await pending(client)
        assert listed[0]["sendFailedAt"] is None
        assert listed[0]["lastSentAt"] is None

    # GIVEN an invitation whose email is still queued
    # WHEN the tutor invites the same student again
    # THEN the API answers 409, and only one email is sent
    async def test_reinviting_while_the_email_is_on_its_way_conflicts(
        self, client, student_account, email_sender
    ):
        await invite(client)

        response = await invite(client)
        await email_sender.deliver()

        assert response.status_code == 409
        assert "already on its way" in response.json()["message"]
        assert len(email_sender.messages) == 1

    # GIVEN an invitation whose email was delivered
    # WHEN the tutor invites the same student again
    # THEN the API answers 409
    async def test_reinviting_a_delivered_invitation_conflicts(self, client, invited):
        assert (await invite(client)).status_code == 409

    # GIVEN an expired invitation whose email was delivered
    # WHEN the tutor invites the same student again
    # THEN a new link is sent, and the old one is no longer found
    async def test_reinviting_an_expired_invitation_sends_a_new_link(
        self, client, invited, email_sender, session
    ):
        await session.execute(
            sa.text("UPDATE student_invitation SET expires_at = now() - interval '1 day'")
        )
        await session.commit()

        response = await invite(client)

        assert response.status_code == 202
        assert response.json()["data"]["expired"] is False
        assert (await client.get(f"/api/v1/invitations/{invited}")).status_code == 404
        await email_sender.deliver()
        fresh = email_sender.token_for("john@lumen.io")
        assert fresh != invited
        assert (await client.get(f"/api/v1/invitations/{fresh}")).status_code == 200

    # GIVEN a student who accepted the invitation of the tutor
    # WHEN the tutor invites the same student again
    # THEN the API answers 409
    async def test_a_student_already_in_the_roster_conflicts(
        self, client, invited, student_headers
    ):
        await client.post(f"/api/v1/invitations/{invited}/accept", headers=student_headers)

        assert (await invite(client)).status_code == 409

    # GIVEN a signed-in student
    # WHEN the student sends an invitation
    # THEN the API answers 403
    async def test_a_student_cannot_invite(self, client, student_account, student_headers):
        response = await invite(client, "eve@lumen.io", headers=student_headers)

        assert response.status_code == 403


class TestList:
    # GIVEN a tutor without invitations
    # WHEN the tutor lists the invitations
    # THEN the API returns an empty list and does not take the path for the id of a student
    async def test_listing_does_not_collide_with_the_student_detail_route(self, client, signed_in):
        response = await client.get("/api/v1/students/invitations")

        assert response.status_code == 200
        assert response.json()["data"]["content"] == []

    # GIVEN a pending invitation of the tutor
    # WHEN another tutor lists the invitations and revokes this one by id
    # THEN the list is empty, and the API answers 404
    async def test_another_tutor_cannot_see_or_revoke_the_invitation(
        self, client, invited, sign_in_elsewhere
    ):
        invitation_id = (await pending(client))[0]["id"]
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"}
        )
        headers = await sign_in_elsewhere(other)

        listed = await client.get("/api/v1/students/invitations", headers=headers)
        revoked = await client.delete(
            f"/api/v1/students/invitations/{invitation_id}", headers=headers
        )

        assert listed.json()["data"]["content"] == []
        assert revoked.status_code == 404


class TestPreview:
    # GIVEN a delivered invitation and a visitor who is not signed in
    # WHEN the visitor opens the link
    # THEN the API returns the name of the tutor, the address and the status of the invitation
    async def test_preview_needs_no_session(self, client, invited):
        client.cookies.clear()

        response = await client.get(f"/api/v1/invitations/{invited}")

        assert response.status_code == 200
        body = response.json()["data"]
        assert body["tutorName"] == "Ada Lovelace"
        assert body["email"] == "john@lumen.io"
        assert body["status"] == "PENDING"
        assert body["expired"] is False

    # GIVEN a token that belongs to no invitation
    # WHEN it is opened
    # THEN the API answers 404
    async def test_an_unknown_token_is_not_found(self, client):
        assert (await client.get("/api/v1/invitations/unknown")).status_code == 404


class TestAccept:
    # GIVEN a delivered invitation
    # WHEN the invited student accepts it
    # THEN the student is in the roster of the tutor, and no pending invitations are left
    async def test_accept_adds_the_student_to_the_roster(self, client, invited, student_headers):
        response = await client.post(
            f"/api/v1/invitations/{invited}/accept", headers=student_headers
        )

        assert response.status_code == 201
        assert response.json()["data"]["email"] == "john@lumen.io"
        roster = (await client.get("/api/v1/students")).json()["data"]["content"]
        assert [entry["email"] for entry in roster] == ["john@lumen.io"]
        assert (await pending(client)) == []

    # GIVEN a delivered invitation for another student
    # WHEN a student with a different address accepts it
    # THEN the API answers 403
    async def test_accept_by_another_student_is_forbidden(self, client, invited, sign_in_elsewhere):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post(
            "/api/v1/auth/register", json=other | {"fullName": "Eve", "role": "STUDENT"}
        )

        response = await client.post(
            f"/api/v1/invitations/{invited}/accept", headers=await sign_in_elsewhere(other)
        )

        assert response.status_code == 403

    # GIVEN a delivered invitation
    # WHEN a tutor accepts it
    # THEN the API answers 403
    async def test_accept_by_a_tutor_is_forbidden(self, client, invited, sign_in_elsewhere):
        response = await client.post(
            f"/api/v1/invitations/{invited}/accept", headers=await sign_in_elsewhere(TUTOR)
        )

        assert response.status_code == 403

    # GIVEN an invitation that the student already accepted
    # WHEN the student accepts it again
    # THEN the API answers 409
    async def test_accept_twice_conflicts(self, client, invited, student_headers):
        await client.post(f"/api/v1/invitations/{invited}/accept", headers=student_headers)

        response = await client.post(
            f"/api/v1/invitations/{invited}/accept", headers=student_headers
        )

        assert response.status_code == 409


class TestDeclineAndRevoke:
    # GIVEN a delivered invitation and a visitor who is not signed in
    # WHEN the visitor declines it
    # THEN the API answers 204, and the invitation is declined
    async def test_decline_needs_no_session(self, client, invited):
        client.cookies.clear()

        response = await client.post(f"/api/v1/invitations/{invited}/decline")

        assert response.status_code == 204
        preview = await client.get(f"/api/v1/invitations/{invited}")
        assert preview.json()["data"]["status"] == "DECLINED"

    # GIVEN a declined invitation
    # WHEN the invited student accepts it
    # THEN the API answers 409
    async def test_a_declined_invitation_cannot_be_accepted(self, client, invited, student_headers):
        await client.post(f"/api/v1/invitations/{invited}/decline")

        response = await client.post(
            f"/api/v1/invitations/{invited}/accept", headers=student_headers
        )

        assert response.status_code == 409

    # GIVEN a delivered invitation
    # WHEN the tutor revokes it
    # THEN the API answers 204, and the link shows that it is revoked
    async def test_revoke_closes_the_invitation(self, client, invited):
        invitation_id = (await pending(client))[0]["id"]

        response = await client.delete(f"/api/v1/students/invitations/{invitation_id}")

        assert response.status_code == 204
        preview = await client.get(f"/api/v1/invitations/{invited}")
        assert preview.json()["data"]["status"] == "REVOKED"

    # GIVEN an expired invitation
    # WHEN the tutor revokes it
    # THEN the API answers 204, and no pending invitations are left
    async def test_an_expired_invitation_can_be_revoked(self, client, invited, session):
        await session.execute(
            sa.text("UPDATE student_invitation SET expires_at = now() - interval '1 minute'")
        )
        await session.commit()
        invitation_id = (await pending(client))[0]["id"]

        response = await client.delete(f"/api/v1/students/invitations/{invitation_id}")

        assert response.status_code == 204
        assert await pending(client) == []
