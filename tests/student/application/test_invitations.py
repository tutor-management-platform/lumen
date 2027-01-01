import re
from datetime import timedelta
from unittest.mock import Mock

import pytest

from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import (
    AccessDeniedError,
    ExternalServiceError,
    InvalidStateError,
    ResourceAlreadyExistsError,
    ResourceNotFoundError,
)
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
    def use_case(self, uow, invitation_repo, tutor_student_repo, get_user_by_email, outbox):
        return InviteStudentUseCase(
            uow, invitation_repo, tutor_student_repo, get_user_by_email, outbox
        )

    # GIVEN an email address in mixed case without an open invitation
    # WHEN the tutor invites it
    # THEN a pending invitation is stored for the address in lower case
    async def test_creates_a_pending_invitation(self, use_case, invitation_repo, tutor_id):
        invitation = await use_case(tutor_id, InviteStudentCommand(email="John@Lumen.io"))

        invitation_repo.create.assert_awaited_once_with(invitation)
        assert invitation.status is InvitationStatus.PENDING
        assert invitation.email == "john@lumen.io"

    # GIVEN an address without an open invitation
    # WHEN the tutor invites it
    # THEN the email is put in the outbox before the commit
    async def test_queues_the_email_before_committing(self, use_case, uow, outbox, tutor_id):
        order = Mock()
        order.attach_mock(outbox.enqueue, "enqueue")
        order.attach_mock(uow.commit, "commit")

        invitation = await use_case(tutor_id, InviteStudentCommand(email="john@lumen.io"))

        outbox.enqueue.assert_awaited_once_with(invitation.id, SendInvitationEmail())
        assert [name for name, *_ in order.mock_calls] == ["enqueue", "commit"]

    # GIVEN an open invitation whose email could not be sent
    # WHEN the tutor invites the same address again
    # THEN the same invitation gets a new link, loses the failure mark and is queued again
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

    # GIVEN an open invitation whose email is queued or already sent
    # WHEN the tutor invites the same address again
    # THEN the request is refused, and no email is queued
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

    # GIVEN an address that has no account or belongs to a tutor
    # WHEN the tutor invites it
    # THEN the invitation is created as for any other address
    @pytest.mark.parametrize("account", ["none", "tutor"])
    async def test_invites_an_address_without_a_student_account_all_the_same(
        self, use_case, get_user_by_email, tutor, invitation_repo, tutor_id, account
    ):
        get_user_by_email.return_value = None if account == "none" else tutor

        await use_case(tutor_id, InviteStudentCommand(email="iryna@lumen.io"))

        invitation_repo.create.assert_awaited_once()

    # GIVEN a student who is already in the roster of the tutor
    # WHEN the tutor invites their address
    # THEN the request is refused, and neither an invitation nor an email is created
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
    def use_case(self, uow, invitation_repo, get_user, email_sender, tutor):
        get_user.return_value = tutor
        return SendInvitationEmailUseCase(uow, invitation_repo, get_user, email_sender, FRONTEND)

    # GIVEN a pending invitation
    # WHEN its email is sent
    # THEN it goes to the invited address
    async def test_emails_the_tutor_invitation_to_the_student(self, use_case, stored, email_sender):
        await use_case(stored.id, last_attempt=False)

        assert email_sender.send.await_args.args[0].to == "john@lumen.io"

    # GIVEN a pending invitation
    # WHEN its email is sent
    # THEN the hash of the link in the email and the time of the send are recorded
    async def test_emails_a_link_whose_hash_is_stored(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        await use_case(stored.id, last_attempt=False)

        assert hash_token(sent_token(email_sender)) == stored.token_hash
        assert stored.token_hash != hash_token("issued-token")
        assert stored.last_sent_at is not None
        invitation_repo.record_send_if_pending.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    # GIVEN an email that cannot be sent and attempts left
    # WHEN the send fails
    # THEN the error reaches the outbox and nothing is recorded
    async def test_a_failed_send_is_left_to_the_retry(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=False)

        invitation_repo.record_send_if_pending.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN an email that cannot be sent and no attempts left
    # WHEN the send fails
    # THEN the failure is recorded and the error reaches the outbox
    async def test_the_last_failed_attempt_marks_the_invitation_failed(
        self, use_case, stored, email_sender, invitation_repo, uow
    ):
        email_sender.send.side_effect = ExternalServiceError("Throttling")

        with pytest.raises(ExternalServiceError):
            await use_case(stored.id, last_attempt=True)

        assert stored.send_failed_at is not None
        assert stored.last_sent_at is None
        invitation_repo.record_send_if_pending.assert_awaited_once_with(stored)
        uow.commit.assert_awaited_once()

    # GIVEN an invitation that is revoked, declined or expired
    # WHEN its email is due
    # THEN nothing is sent and nothing is saved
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

    # GIVEN an invitation that no longer exists, or whose tutor no longer exists
    # WHEN its email is due
    # THEN nothing is sent
    @pytest.mark.parametrize("gone", ["invitation", "tutor"])
    async def test_sends_nothing_when_the_invitation_or_tutor_is_gone(
        self, use_case, stored, email_sender, invitation_repo, get_user, gone
    ):
        lookup = invitation_repo.get_by_id if gone == "invitation" else get_user
        lookup.return_value = None

        await use_case(stored.id, last_attempt=False)

        email_sender.send.assert_not_awaited()


# GIVEN a tutor with seven pending invitations
# WHEN the tutor asks for a page of them
# THEN the page of the repository is returned for exactly this status and page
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
    def use_case(self, invitation_repo, get_user, tutor):
        get_user.return_value = tutor
        return GetInvitationPreviewUseCase(invitation_repo, get_user)

    # GIVEN an invitation with a known token
    # WHEN its preview is opened by the token
    # THEN it is found by the hash of the token and shown with the name of the tutor
    async def test_shows_the_tutor_and_the_invitation(
        self, use_case, invitation_repo, make_invitation
    ):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        preview = await use_case("issued-token")

        invitation_repo.get_by_token_hash.assert_awaited_once_with(hash_token("issued-token"))
        assert preview.invitation == invitation
        assert preview.tutor.full_name == "Iryna Melnyk"

    # GIVEN a token that belongs to no invitation
    # WHEN its preview is opened
    # THEN the invitation is reported as not found
    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")

    # GIVEN an invitation whose tutor no longer has an account
    # WHEN its preview is opened
    # THEN the invitation is reported as not found, and not the user
    @pytest.mark.usefixtures("pending")
    async def test_hides_an_invitation_whose_tutor_is_gone(self, use_case, get_user):
        get_user.return_value = None

        with pytest.raises(ResourceNotFoundError, match="StudentInvitation"):
            await use_case("issued-token")


class TestAcceptInvitation:
    @pytest.fixture
    def use_case(self, uow, invitation_repo, tutor_student_repo, get_user):
        return AcceptInvitationUseCase(uow, invitation_repo, tutor_student_repo, get_user)

    # GIVEN a pending invitation for the address of the student
    # WHEN the student accepts it
    # THEN the invitation is accepted, and the student is an active entry in the roster of the tutor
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

    # GIVEN an invitation whose address differs from the account only in letter case
    # WHEN the student accepts it
    # THEN the student is added to the roster
    async def test_accepts_regardless_of_the_address_case(
        self, use_case, invitation_repo, make_invitation, get_user, make_student, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = make_invitation(email="John@Lumen.IO")
        get_user.return_value = make_student(id=student_id, email="john@lumen.io")

        entry = await use_case(student_id, "issued-token")

        assert entry.entry.student_id == student_id

    # GIVEN a pending invitation for another address
    # WHEN the student accepts it
    # THEN access is denied, and the student is not added to the roster
    async def test_another_address_is_denied(
        self, use_case, pending, get_user, make_student, student_id, tutor_student_repo
    ):
        get_user.return_value = make_student(id=student_id, email="eve@lumen.io")

        with pytest.raises(AccessDeniedError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()

    # GIVEN a student whose account no longer exists
    # WHEN the student accepts a pending invitation
    # THEN access is denied, and the student is not added to the roster
    @pytest.mark.usefixtures("pending")
    async def test_an_account_that_is_gone_is_denied(
        self, use_case, get_user, student_id, tutor_student_repo
    ):
        get_user.return_value = None

        with pytest.raises(AccessDeniedError):
            await use_case(student_id, "issued-token")

        tutor_student_repo.create.assert_not_awaited()

    # GIVEN a token that belongs to no invitation
    # WHEN the student accepts it
    # THEN the invitation is reported as not found, and nothing is stored
    async def test_an_unknown_token_is_not_found(
        self, use_case, invitation_repo, tutor_student_repo, uow, student_id
    ):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_id, "unknown")

        tutor_student_repo.create.assert_not_awaited()
        uow.commit.assert_not_awaited()

    # GIVEN an expired invitation
    # WHEN the student accepts it
    # THEN the request is refused, and nothing is stored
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

    # GIVEN a student who is already in the roster of the tutor
    # WHEN the student accepts a pending invitation
    # THEN the request is refused, and the invitation stays pending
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

    # GIVEN a pending invitation
    # WHEN it is declined by its token
    # THEN its new status is stored and saved
    async def test_declines(self, use_case, invitation_repo, make_invitation, uow):
        invitation = make_invitation()
        invitation_repo.get_by_token_hash.return_value = invitation

        await use_case("issued-token")

        assert invitation.status is InvitationStatus.DECLINED
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    # GIVEN a token that belongs to no invitation
    # WHEN it is declined
    # THEN the invitation is reported as not found
    async def test_an_unknown_token_is_not_found(self, use_case, invitation_repo):
        invitation_repo.get_by_token_hash.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case("unknown")

    # GIVEN an invitation that was already revoked
    # WHEN it is declined by its token
    # THEN the request is refused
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

    # GIVEN a pending invitation of the tutor
    # WHEN the tutor revokes it
    # THEN its new status is stored and saved
    async def test_revokes(self, use_case, invitation_repo, make_invitation, uow, tutor_id):
        invitation = make_invitation()
        invitation_repo.get_for_tutor.return_value = invitation

        await use_case(tutor_id, invitation.id)

        assert invitation.status is InvitationStatus.REVOKED
        invitation_repo.get_for_tutor.assert_awaited_once_with(tutor_id, invitation.id)
        invitation_repo.update.assert_awaited_once_with(invitation)
        uow.commit.assert_awaited_once()

    # GIVEN an invitation that the tutor does not have
    # WHEN the tutor revokes it
    # THEN the invitation is reported as not found, and nothing is stored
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

    # GIVEN an invitation that was already declined
    # WHEN the tutor revokes it
    # THEN the request is refused
    async def test_an_answered_invitation_cannot_be_revoked(
        self, use_case, invitation_repo, make_invitation, tutor_id
    ):
        invitation = make_invitation()
        invitation.decline()
        invitation_repo.get_for_tutor.return_value = invitation

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, invitation.id)
