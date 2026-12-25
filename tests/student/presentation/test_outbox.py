import pytest
import sqlalchemy as sa

from lumen.core.db.session import get_engine
from lumen.core.outbox.message import MAX_ATTEMPTS


async def invite(client, email: str = "john@lumen.io"):
    return await client.post("/api/students/invitations", json={"email": email})


async def scalar(query: str) -> object:
    async with get_engine().begin() as connection:
        return (await connection.execute(sa.text(query))).scalar_one_or_none()


async def pending(client) -> list[dict]:
    return (await client.get("/api/students/invitations")).json()["content"]


async def revoked(client) -> list[dict]:
    return (await client.get("/api/students/invitations?status=REVOKED")).json()["content"]


class TestSendInvitationEmail:
    async def test_queues_no_token_and_no_body(self, client, signed_in):
        await invite(client)

        assert await scalar("SELECT payload::text FROM outbox") == "{}"

    async def test_a_revoked_invitation_is_never_emailed(self, client, signed_in, email_sender):
        invitation_id = (await invite(client)).json()["id"]
        await client.delete(f"/api/students/invitations/{invitation_id}")

        await email_sender.deliver()

        assert email_sender.messages == []
        assert await scalar("SELECT status FROM outbox") == "DONE"

    async def test_giving_up_marks_the_invitation_failed(self, client, signed_in, email_sender):
        await invite(client)
        email_sender.fail = True
        async with get_engine().begin() as connection:
            await connection.execute(
                sa.text("UPDATE outbox SET attempts = :attempts"), {"attempts": MAX_ATTEMPTS - 1}
            )

        await email_sender.deliver()

        assert await scalar("SELECT status FROM outbox") == "DEAD"
        [invitation] = await pending(client)
        assert invitation["sendFailedAt"] is not None
        assert invitation["lastSentAt"] is None

    async def test_a_failed_invitation_can_be_invited_again(self, client, signed_in, email_sender):
        await invite(client)
        email_sender.fail = True
        async with get_engine().begin() as connection:
            await connection.execute(
                sa.text("UPDATE outbox SET attempts = :attempts"), {"attempts": MAX_ATTEMPTS - 1}
            )
        await email_sender.deliver()
        email_sender.fail = False

        response = await invite(client)
        await email_sender.deliver()

        assert response.status_code == 202
        assert [message.to for message in email_sender.messages] == ["john@lumen.io"]
        [invitation] = await pending(client)
        assert invitation["sendFailedAt"] is None
        assert invitation["lastSentAt"] is not None

    @pytest.fixture
    async def revoked_during_the_send(self, client, signed_in, email_sender, interrupt) -> None:
        invitation_id = (await invite(client)).json()["id"]
        interrupt(
            type(email_sender),
            "send",
            lambda: client.delete(f"/api/students/invitations/{invitation_id}"),
            before=True,
        )

    async def test_an_invitation_revoked_during_the_send_stays_revoked(
        self, revoked_during_the_send, client, email_sender
    ):
        """GIVEN an invitation that the tutor revokes while its email is being sent
        WHEN the send succeeds
        THEN it stays revoked, the link in the email is unknown and nothing is sent again"""
        await email_sender.deliver()
        await email_sender.deliver()

        [invitation] = await revoked(client)
        link = await client.get(f"/api/invitations/{email_sender.token_for('john@lumen.io')}")
        assert invitation["lastSentAt"] is None
        assert link.status_code == 404
        assert len(email_sender.messages) == 1
        assert await scalar("SELECT status FROM outbox") == "DONE"

    async def test_an_invitation_revoked_during_the_last_failed_send_stays_revoked(
        self, revoked_during_the_send, client, email_sender
    ):
        """GIVEN an invitation that the tutor revokes during the last attempt to send its email
        WHEN that attempt fails
        THEN it stays revoked without a failure mark and the outbox gives up"""
        email_sender.fail = True
        async with get_engine().begin() as connection:
            await connection.execute(
                sa.text("UPDATE outbox SET attempts = :attempts"), {"attempts": MAX_ATTEMPTS - 1}
            )

        await email_sender.deliver()

        [invitation] = await revoked(client)
        assert invitation["sendFailedAt"] is None
        assert await scalar("SELECT status FROM outbox") == "DEAD"
