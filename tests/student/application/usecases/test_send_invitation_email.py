import pytest

from lumen.core.email import EmailMessage
from lumen.core.errors import ExternalServiceError
from lumen.student.application.dto import IssuedInvitation
from lumen.student.application.usecases import SendInvitationEmailUseCase
from lumen.student.domain.entities import hash_token

MESSAGE = EmailMessage(to="john@lumen.io", subject="Invitation", text="link", html="<p>link</p>")


@pytest.fixture
def use_case(uow, invitation_repo, email_sender):
    return SendInvitationEmailUseCase(uow, invitation_repo, email_sender)


@pytest.fixture
def stored(invitation_repo, make_invitation):
    invitation = make_invitation()
    invitation_repo.get_by_id.return_value = invitation
    return invitation


def issued(invitation) -> IssuedInvitation:
    return IssuedInvitation(invitation=invitation.model_copy(), message=MESSAGE)


class TestSendInvitationEmail:
    async def test_marks_a_delivered_invitation_sent(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        await use_case(issued(stored))

        email_sender.send.assert_awaited_once_with(MESSAGE)
        assert stored.last_sent_at is not None
        invitation_repo.update.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    async def test_marks_a_failed_send(self, use_case, stored, email_sender, invitation_repo):
        email_sender.send.side_effect = ExternalServiceError("MessageRejected")

        await use_case(issued(stored))

        assert stored.send_failed_at is not None
        assert stored.last_sent_at is None
        invitation_repo.update.assert_awaited_once_with(stored)

    async def test_skips_an_invitation_reissued_since(self, use_case, stored, email_sender):
        stale = issued(stored)
        stored.token_hash = hash_token("newer-token")

        await use_case(stale)

        email_sender.send.assert_not_awaited()

    async def test_skips_a_revoked_invitation(self, use_case, stored, email_sender):
        stored.revoke()

        await use_case(issued(stored))

        email_sender.send.assert_not_awaited()

    async def test_skips_a_deleted_invitation(
        self, use_case, stored, email_sender, invitation_repo
    ):
        invitation_repo.get_by_id.return_value = None

        await use_case(issued(stored))

        email_sender.send.assert_not_awaited()
