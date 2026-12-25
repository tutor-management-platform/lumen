import re
from datetime import timedelta
from unittest.mock import Mock

import pytest

from lumen.core.errors import (
    AccessDeniedError,
    ExternalServiceError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
from lumen.shared.domain.mixins import utcnow
from lumen.shared.pagination import Page, PageRequest
from lumen.student.application.invitations import (
    AcceptInvitationUseCase,
    DeclineInvitationUseCase,
    GetInvitationPreviewUseCase,
    GetInvitationsUseCase,
    InviteStudentCommand,
    InviteStudentUseCase,
    RevokeInvitationUseCase,
    SendInvitationEmail,
    SendInvitationEmailUseCase,
)
from lumen.student.domain.invitation import InvitationStatus, hash_token
from lumen.student.domain.student import StudentStatus

FRONTEND = "http://localhost:5173"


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


@pytest.fixture
def pending(invitation_repo, make_invitation):
    invitation = make_invitation()
    invitation_repo.get_by_token_hash.return_value = invitation
    return invitation


class TestInviteStudent:
    @pytest.fixture
    def use_case(self, uow, invitation_repo, tutor_student_repo, user_repo, outbox):
        return InviteStudentUseCase(uow, invitation_repo, tutor_student_repo, user_repo, outbox)

    async def test_creates_a_pending_invitation(self, use_case, invitation_repo, tutor_id):
        invitation = await use_case(tutor_id, InviteStudentCommand(email="John@Lumen.io"))

        invitation_repo.create.assert_awaited_once_with(invitation)
        assert invitation.status is InvitationStatus.PENDING
        assert invitation.email == "john@lumen.io"

    async def test_queues_the_email_before_committing(self, use_case, uow, outbox, tutor_id):
        order = Mock()
        order.attach_mock(outbox.enqueue, "enqueue")
        order.attach_mock(uow.commit, "commit")

        invitation = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        outbox.enqueue.assert_awaited_once_with(invitation.id, SendInvitationEmail())
        assert [name for name, *_ in order.mock_calls] == ["enqueue", "commit"]

    async def test_renews_and_requeues_a_failed_invitation(
        self, use_case, invitation_repo, outbox, make_invitation, tutor_id
    ):
        existing = make_invitation(send_failed_at=utcnow())
        invitation_repo.get_pending.return_value = existing

        invitation = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()
        invitation_repo.update.assert_awaited_once_with(existing)
        outbox.enqueue.assert_awaited_once_with(existing.id, SendInvitationEmail())
        assert invitation.send_failed_at is None
        assert invitation.token_hash != hash_token("issued-token")

    @pytest.mark.parametrize("sent", [False, True], ids=["queued", "sent"])
    async def test_reinviting_while_the_email_is_on_its_way_conflicts(
        self, use_case, invitation_repo, outbox, uow, make_invitation, tutor_id, sent
    ):
        invitation_repo.get_pending.return_value = make_invitation(
            last_sent_at=utcnow() if sent else None
        )

        with pytest.raises(InvalidStateError, match="already on its way"):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        outbox.enqueue.assert_not_awaited()
        uow.commit.assert_not_awaited()

    @pytest.mark.parametrize("account", ["none", "tutor"])
    async def test_invites_an_address_without_a_student_account_all_the_same(
        self, use_case, user_repo, tutor_user, invitation_repo, tutor_id, account
    ):
        user_repo.get_by_email.return_value = None if account == "none" else tutor_user

        await use_case(tutor_id, InviteStudentCommand(email="iryna@lumen.io"))

        invitation_repo.create.assert_awaited_once()

    async def test_refuses_a_student_already_in_the_roster(
        self, use_case, tutor_student_repo, invitation_repo, outbox, tutor_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        invitation_repo.create.assert_not_awaited()
        outbox.enqueue.assert_not_awaited()


class TestSendInvitationEmail:
    @pytest.fixture
    def use_case(self, uow, invitation_repo, user_repo, email_sender, tutor_user):
        user_repo.get_by_id.return_value = tutor_user
        return SendInvitationEmailUseCase(uow, invitation_repo, user_repo, email_sender, FRONTEND)

    async def test_emails_the_tutor_invitation_to_the_student(self, use_case, stored, email_sender):
        await use_case(stored.id, last_attempt=False)

        assert email_sender.send.await_args.args[0].to == "john@lumen.io"

    async def test_emails_a_link_whose_hash_is_stored(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        """GIVEN a pending invitation
        WHEN its email is sent
        THEN the hash of the link in the email and the time of the send are recorded"""
        await use_case(stored.id, last_attempt=False)

        assert hash_token(sent_token(email_sender)) == stored.token_hash
        assert stored.token_hash != hash_token("issued-token")
        assert stored.last_sent_at is not None
        invitation_repo.record_send_if_pending.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    async def test_a_failed_send_is_left_to_the_retry(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        """GIVEN an email that cannot be sent and attempts left
        WHEN the send fails
        THEN the error reaches the outbox and nothing is recorded"""
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=False)

        invitation_repo.record_send_if_pending.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_the_last_failed_attempt_marks_the_invitation_failed(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        """GIVEN an email that cannot be sent and no attempts left
        WHEN the send fails
        THEN the failure is recorded and the error reaches the outbox"""
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=True)

        assert stored.send_failed_at is not None
        assert stored.last_sent_at is None
        invitation_repo.record_send_if_pending.assert_awaited_once_with(stored)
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

    @pytest.mark.parametrize("gone", ["invitation", "tutor"])
    async def test_sends_nothing_when_the_invitation_or_tutor_is_gone(
        self, use_case, stored, email_sender, invitation_repo, user_repo, gone
    ):
        repo = invitation_repo if gone == "invitation" else user_repo
        repo.get_by_id.return_value = None

        await use_case(stored.id, last_attempt=False)

        email_sender.send.assert_not_awaited()


async def test_pages_the_tutors_invitations(invitation_repo, make_invitation, tutor_id):
    invitations = [make_invitation(), make_invitation(email="other@lumen.io")]
    invitation_repo.list_for_tutor.return_value = Page(items=invitations, total=7)
    page_request = PageRequest(page=1, size=2)

    page = await GetInvitationsUseCase(invitation_repo)(
        tutor_id, InvitationStatus.PENDING, page_request
    )

    assert page == Page(items=invitations, total=7)
    invitation_repo.list_for_tutor.assert_awaited_once_with(
        tutor_id, InvitationStatus.PENDING, page_request
    )


class TestGetInvitationPreview:
    @pytest.fixture
    def use_case(self, invitation_repo, user_repo, tutor_user):
        user_repo.get_by_id.return_value = tutor_user
        return GetInvitationPreviewUseCase(invitation_repo, user_repo)

    async def test_shows_the_tutor_and_the_invitation(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        preview = await use_case("issued-token")

        invitation_repo.get_by_token_hash.assert_awaited_once_with(hash_token("issued-token"))
        assert preview.invitation == invitation
        assert preview.tutor.full_name == "Iryna Melnyk"

    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")


class TestAcceptInvitation:
    @pytest.fixture
    def use_case(self, uow, invitation_repo, tutor_student_repo, user_repo):
        return AcceptInvitationUseCase(uow, invitation_repo, tutor_student_repo, user_repo)

    async def test_adds_the_student_to_the_roster(
        self, use_case, pending, tutor_student_repo, invitation_repo, uow, student_id, tutor_id
    ):
        entry = await use_case(student_id, "issued-token")

        assert pending.status is InvitationStatus.ACCEPTED
        invitation_repo.update.assert_awaited_once_with(pending)
        tutor_student_repo.create.assert_awaited_once_with(entry.entry)
        assert entry.entry.tutor_id == tutor_id
        assert entry.entry.student_id == student_id
        assert entry.entry.status is StudentStatus.ACTIVE
        assert entry.student.email == "john@lumen.io"
        uow.commit.assert_awaited_once()

    async def test_accepts_regardless_of_the_address_case(
        self, use_case, invitation_repo, make_invitation, user_repo, make_student, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = make_invitation(email="John@Lumen.IO")
        user_repo.get_by_id.return_value = make_student(id=student_id, email="john@lumen.io")

        entry = await use_case(student_id, "issued-token")

        assert entry.entry.student_id == student_id

    async def test_another_address_is_denied(
        self, use_case, pending, user_repo, make_student, student_id, tutor_student_repo
    ):
        user_repo.get_by_id.return_value = make_student(id=student_id, email="eve@lumen.io")

        with pytest.raises(AccessDeniedError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()

    async def test_an_unknown_token_is_not_found(
        self, use_case, invitation_repo, tutor_student_repo, uow, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, "unknown")

        tutor_student_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_an_expired_invitation_is_refused(
        self, use_case, invitation_repo, make_invitation, tutor_student_repo, uow, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = make_invitation(
            expires_at=utcnow() - timedelta(seconds=1)
        )

        with pytest.raises(InvalidStateError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_a_student_already_in_the_roster_is_refused_and_the_invitation_stays_open(
        self, use_case, pending, tutor_student_repo, student_id
    ):
        tutor_student_repo.exists.return_value = True

        with pytest.raises(ResourceAlreadyExistsError):
            await use_case(student_id, "issued-token")

        assert pending.status is InvitationStatus.PENDING


class TestDeclineInvitation:
    @pytest.fixture
    def use_case(self, uow, invitation_repo):
        return DeclineInvitationUseCase(uow, invitation_repo)

    async def test_declines(self, use_case, invitation_repo, make_invitation, uow):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        await use_case("issued-token")

        assert invitation.status is InvitationStatus.DECLINED
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")

    async def test_an_answered_invitation_cannot_be_declined(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        invitation.revoke()
        invitation_repo.get_by_token_hash.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case("issued-token")


class TestRevokeInvitation:
    @pytest.fixture
    def use_case(self, uow, invitation_repo):
        return RevokeInvitationUseCase(uow, invitation_repo)

    async def test_revokes(self, use_case, invitation_repo, make_invitation, uow, tutor_id):
        invitation = make_invitation()
        invitation_repo.get_for_tutor.return_value = invitation

        await use_case(tutor_id, invitation.id)

        assert invitation.status is InvitationStatus.REVOKED
        invitation_repo.get_for_tutor.assert_awaited_once_with(tutor_id, invitation.id)
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    async def test_writes_nothing_when_the_tutor_has_no_such_invitation(
        self, use_case, invitation_repo, make_invitation, uow, tutor_id
    ):
        invitation = make_invitation()
        invitation_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "StudentInvitation", invitation.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, invitation.id)

        invitation_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()

    async def test_an_answered_invitation_cannot_be_revoked(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation = make_invitation()
        invitation.decline()
        invitation_repo.get_for_tutor.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, invitation.id)
