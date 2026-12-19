import pytest
import sqlalchemy as sa

TUTOR = {"email": "ada@lumen.io", "password": "s3cret-password"}


async def invite(client, email: str = "john@lumen.io", headers=None):
    return await client.post("/api/students/invitations", json={"email": email}, headers=headers)


async def pending(client) -> list[dict]:
    return (await client.get("/api/students/invitations")).json()["content"]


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


class TestInvite:
    async def test_inviting_answers_202_and_queues_one_email(
        self, client, student_account, email_sender
    ):
        response = await invite(client)

        assert response.status_code == 202
        assert response.json()["email"] == "john@lumen.io"
        assert response.json()["lastSentAt"] is None
        assert email_sender.messages == []

        await email_sender.deliver()

        assert [message.to for message in email_sender.messages] == ["john@lumen.io"]
        listed = await pending(client)
        assert len(listed) == 1
        assert listed[0]["lastSentAt"] is not None
        assert listed[0]["sendFailedAt"] is None
        assert listed[0]["expired"] is False

    async def test_inviting_an_unknown_address_answers_the_same(
        self, client, signed_in, email_sender
    ):
        response = await invite(client, "nobody@lumen.io")
        await email_sender.deliver()

        assert response.status_code == 202
        assert email_sender.messages[0].to == "nobody@lumen.io"

    async def test_inviting_a_tutor_address_answers_the_same(self, client, signed_in):
        response = await invite(client, "ada@lumen.io")

        assert response.status_code == 202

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

    async def test_reinviting_while_the_email_is_on_its_way_conflicts(
        self, client, student_account, email_sender
    ):
        await invite(client)

        response = await invite(client)
        await email_sender.deliver()

        assert response.status_code == 409
        assert "already on its way" in response.json()["message"]
        assert len(email_sender.messages) == 1

    async def test_reinviting_a_delivered_invitation_conflicts(self, client, invited):
        assert (await invite(client)).status_code == 409

    async def test_reinviting_an_expired_invitation_sends_a_new_link(
        self, client, invited, email_sender, session
    ):
        await session.execute(
            sa.text("UPDATE student_invitation SET expires_at = now() - interval '1 day'")
        )
        await session.commit()

        response = await invite(client)

        assert response.status_code == 202
        assert response.json()["expired"] is False
        assert (await client.get(f"/api/invitations/{invited}")).status_code == 404
        await email_sender.deliver()
        fresh = email_sender.token_for("john@lumen.io")
        assert fresh != invited
        assert (await client.get(f"/api/invitations/{fresh}")).status_code == 200

    async def test_a_student_already_in_the_roster_conflicts(
        self, client, invited, student_headers
    ):
        await client.post(f"/api/invitations/{invited}/accept", headers=student_headers)

        assert (await invite(client)).status_code == 409

    async def test_a_student_cannot_invite(self, client, student_account, student_headers):
        response = await invite(client, "eve@lumen.io", headers=student_headers)

        assert response.status_code == 403


class TestList:
    async def test_listing_does_not_collide_with_the_student_detail_route(self, client, signed_in):
        response = await client.get("/api/students/invitations")

        assert response.status_code == 200
        assert response.json()["content"] == []

    async def test_another_tutor_cannot_see_or_revoke_the_invitation(
        self, client, invited, sign_in_elsewhere
    ):
        invitation_id = (await pending(client))[0]["id"]
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "TUTOR"})
        headers = await sign_in_elsewhere(other)

        listed = await client.get("/api/students/invitations", headers=headers)
        revoked = await client.delete(f"/api/students/invitations/{invitation_id}", headers=headers)

        assert listed.json()["content"] == []
        assert revoked.status_code == 404


class TestPreview:
    async def test_preview_needs_no_session(self, client, invited):
        client.cookies.clear()

        response = await client.get(f"/api/invitations/{invited}")

        assert response.status_code == 200
        body = response.json()
        assert body["tutorName"] == "Ada Lovelace"
        assert body["email"] == "john@lumen.io"
        assert body["status"] == "PENDING"
        assert body["expired"] is False

    async def test_an_unknown_token_is_not_found(self, client):
        assert (await client.get("/api/invitations/unknown")).status_code == 404


class TestAccept:
    async def test_accept_adds_the_student_to_the_roster(self, client, invited, student_headers):
        response = await client.post(f"/api/invitations/{invited}/accept", headers=student_headers)

        assert response.status_code == 201
        assert response.json()["email"] == "john@lumen.io"
        roster = (await client.get("/api/students")).json()["content"]
        assert [entry["email"] for entry in roster] == ["john@lumen.io"]
        assert (await pending(client)) == []

    async def test_accept_by_another_student_is_forbidden(self, client, invited, sign_in_elsewhere):
        other = {"email": "eve@lumen.io", "password": "s3cret-password"}
        await client.post("/api/auth/register", json=other | {"fullName": "Eve", "role": "STUDENT"})

        response = await client.post(
            f"/api/invitations/{invited}/accept", headers=await sign_in_elsewhere(other)
        )

        assert response.status_code == 403

    async def test_accept_by_a_tutor_is_forbidden(self, client, invited, sign_in_elsewhere):
        response = await client.post(
            f"/api/invitations/{invited}/accept", headers=await sign_in_elsewhere(TUTOR)
        )

        assert response.status_code == 403

    async def test_accept_twice_conflicts(self, client, invited, student_headers):
        await client.post(f"/api/invitations/{invited}/accept", headers=student_headers)

        response = await client.post(f"/api/invitations/{invited}/accept", headers=student_headers)

        assert response.status_code == 409

    async def test_accept_needs_a_session(self, client, invited):
        client.cookies.clear()

        assert (await client.post(f"/api/invitations/{invited}/accept")).status_code == 401


class TestDeclineAndRevoke:
    async def test_decline_needs_no_session(self, client, invited):
        client.cookies.clear()

        response = await client.post(f"/api/invitations/{invited}/decline")

        assert response.status_code == 204
        assert (await client.get(f"/api/invitations/{invited}")).json()["status"] == "DECLINED"

    async def test_a_declined_invitation_cannot_be_accepted(self, client, invited, student_headers):
        await client.post(f"/api/invitations/{invited}/decline")

        response = await client.post(f"/api/invitations/{invited}/accept", headers=student_headers)

        assert response.status_code == 409

    async def test_revoke_closes_the_invitation(self, client, invited):
        invitation_id = (await pending(client))[0]["id"]

        response = await client.delete(f"/api/students/invitations/{invitation_id}")

        assert response.status_code == 204
        assert (await client.get(f"/api/invitations/{invited}")).json()["status"] == "REVOKED"

    async def test_an_expired_invitation_can_be_revoked(self, client, invited, session):
        await session.execute(
            sa.text("UPDATE student_invitation SET expires_at = now() - interval '1 minute'")
        )
        await session.commit()
        invitation_id = (await pending(client))[0]["id"]

        response = await client.delete(f"/api/students/invitations/{invitation_id}")

        assert response.status_code == 204
        assert await pending(client) == []
