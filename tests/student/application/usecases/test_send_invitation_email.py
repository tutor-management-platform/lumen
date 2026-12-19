import re
from datetime import timedelta

import pytest

from lumen.core.errors import ExternalServiceError
from lumen.shared.domain.mixins import utcnow
from lumen.student.application.usecases import SendInvitationEmailUseCase
from lumen.student.domain.entities import hash_token

FRONTEND = "http://localhost:5173"


@pytest.fixture
def use_case(uow, invitation_repo, user_repo, email_sender, tutor_user):
    user_repo.get_by_id.return_value = tutor_user
    return SendInvitationEmailUseCase(uow, invitation_repo, user_repo, email_sender, FRONTEND)


@pytest.fixture
def stored(invitation_repo, make_invitation):
    invitation = make_invitation()
    invitation_repo.get_by_id.return_value = invitation
    return invitation


def sent_token(email_sender) -> str:
    message = email_sender.send.await_args.args[0]
    match = re.search(rf"{FRONTEND}/invitations/([A-Za-z0-9_-]+)", message.text)
    assert match is not None
    return match.group(1)


class TestSendInvitationEmail:
    async def test_emails_the_tutor_invitation_to_the_student(self, use_case, stored, email_sender):
        await use_case(stored.id, last_attempt=False)

        message = email_sender.send.await_args.args[0]
        assert message.to == "john@lumen.io"
        assert message.subject == "Iryna Melnyk invited you to Lumen"

    async def test_emails_a_link_whose_hash_is_stored(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        await use_case(stored.id, last_attempt=False)

        assert hash_token(sent_token(email_sender)) == stored.token_hash
        assert stored.token_hash != hash_token("issued-token")
        assert stored.last_sent_at is not None
        invitation_repo.update.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    async def test_a_failed_send_is_left_to_the_retry(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=False)

        invitation_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_the_last_failed_attempt_marks_the_invitation_failed(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=True)

        assert stored.send_failed_at is not None
        assert stored.last_sent_at is None
        invitation_repo.update.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    @pytest.mark.parametrize(
        "close",
        [
            lambda invitation: invitation.revoke(),
            lambda invitation: invitation.decline(),
            lambda invitation: setattr(invitation, "expires_at", utcnow() - timedelta(seconds=1)),
        ],
        ids=["revoked", "declined", "expired"],
    )
    async def test_sends_nothing_for_a_closed_invitation(
        self, use_case, stored, email_sender, uow, close
    ):
        close(stored)

        await use_case(stored.id, last_attempt=False)

        email_sender.send.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_sends_nothing_for_a_deleted_invitation(
        self, use_case, stored, email_sender, invitation_repo
    ):
        invitation_repo.get_by_id.return_value = None

        await use_case(stored.id, last_attempt=False)

        email_sender.send.assert_not_awaited()

    async def test_sends_nothing_when_the_tutor_is_gone(
        self, use_case, stored, email_sender, user_repo
    ):
        user_repo.get_by_id.return_value = None

        await use_case(stored.id, last_attempt=False)

        email_sender.send.assert_not_awaited()
