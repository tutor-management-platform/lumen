from datetime import timedelta
from uuid import uuid4

import pytest

from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.errors import InvalidStateError
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation, hash_token


@pytest.fixture
def make_invitation():
    def build(**overrides) -> StudentInvitation:
        defaults = {
            "tutor_id": UserId(uuid4()),
            "email": "anna@example.com",
            "token_hash": hash_token("first-token"),
        }
        return StudentInvitation(**(defaults | overrides))

    return build


@pytest.fixture
def invitation(make_invitation) -> StudentInvitation:
    return make_invitation()


class TestTokens:
    # GIVEN one tutor and one email address
    # WHEN two invitations are issued for them
    # THEN each has a different token hash
    def test_every_issue_stores_a_different_hash(self):
        tutor_id = UserId(uuid4())

        assert (
            StudentInvitation.issue(tutor_id, "anna@example.com").token_hash
            != StudentInvitation.issue(tutor_id, "anna@example.com").token_hash
        )

    # GIVEN a pending invitation
    # WHEN a new link is made twice
    # THEN the tokens differ, and only the hash of the second one is kept
    def test_new_link_retires_the_previous_token_and_keeps_only_the_new_hash(self, invitation):
        first = invitation.new_link()

        second = invitation.new_link()

        assert second != first
        assert len(second) >= 43
        assert invitation.token_hash == hash_token(second)


class TestCreate:
    # GIVEN a tutor and an email address in mixed case
    # WHEN an invitation is issued
    # THEN it is pending, belongs to the tutor and has the address in lower case
    def test_issue_opens_a_pending_invitation_for_the_tutor(self):
        tutor_id = UserId(uuid4())

        invitation = StudentInvitation.issue(tutor_id, "Anna@Example.com")

        assert invitation.tutor_id == tutor_id
        assert invitation.email == "anna@example.com"
        assert invitation.status is InvitationStatus.PENDING

    # GIVEN a new invitation
    # WHEN its state is read
    # THEN it is pending and open, and it expires in seven days
    def test_a_new_invitation_is_pending_for_seven_days(self, invitation):
        assert invitation.status is InvitationStatus.PENDING
        assert abs(invitation.expires_at - invitation.created_at - timedelta(days=7)) < timedelta(
            seconds=1
        )
        assert invitation.is_open
        assert not invitation.is_expired

    # GIVEN an invitation whose expiry time has passed
    # WHEN its state is read
    # THEN it is expired and no longer open
    def test_an_invitation_past_its_expiry_is_expired(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        assert invitation.is_expired
        assert not invitation.is_open


class TestAnswer:
    # GIVEN a pending invitation
    # WHEN it is accepted, declined or revoked
    # THEN it has the matching status and the time of the answer, and it is no longer open
    @pytest.mark.parametrize(
        ("answer", "status"),
        [
            ("accept", InvitationStatus.ACCEPTED),
            ("decline", InvitationStatus.DECLINED),
            ("revoke", InvitationStatus.REVOKED),
        ],
        ids=["accept", "decline", "revoke"],
    )
    def test_an_answer_closes_the_invitation(self, invitation, answer, status):
        getattr(invitation, answer)()

        assert invitation.status is status
        assert invitation.responded_at is not None
        assert not invitation.is_open

    # GIVEN an accepted invitation
    # WHEN it is accepted, declined or revoked again
    # THEN the change is refused
    @pytest.mark.parametrize("answer", ["accept", "decline", "revoke"])
    def test_an_answered_invitation_cannot_be_answered_again(self, invitation, answer):
        invitation.accept()

        with pytest.raises(InvalidStateError):
            getattr(invitation, answer)()

    # GIVEN an expired invitation
    # WHEN it is accepted
    # THEN the change is refused
    def test_an_expired_invitation_cannot_be_accepted(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        with pytest.raises(InvalidStateError):
            invitation.accept()

    # GIVEN an expired invitation
    # WHEN it is revoked
    # THEN it has the status revoked
    def test_an_expired_invitation_can_still_be_revoked(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        invitation.revoke()

        assert invitation.status is InvitationStatus.REVOKED


class TestRenew:
    # GIVEN an open invitation whose email is queued or already sent
    # WHEN it is renewed
    # THEN the change is refused, because the email is on its way
    @pytest.mark.parametrize(
        "sent_ago",
        [None, timedelta(0), timedelta(days=1)],
        ids=["queued", "just-sent", "sent-yesterday"],
    )
    def test_an_invitation_on_its_way_cannot_be_renewed(self, make_invitation, sent_ago):
        invitation = make_invitation(last_sent_at=None if sent_ago is None else utcnow() - sent_ago)

        with pytest.raises(InvalidStateError, match="already on its way"):
            invitation.renew()

    # GIVEN an invitation whose email could not be sent
    # WHEN it is renewed
    # THEN it has a new token hash, no failure mark and a full week until it expires
    def test_a_failed_invitation_is_renewed_with_a_fresh_hash(self, make_invitation):
        invitation = make_invitation(
            send_failed_at=utcnow(), expires_at=utcnow() + timedelta(days=1)
        )

        invitation.renew()

        assert invitation.token_hash != hash_token("first-token")
        assert invitation.send_failed_at is None
        assert invitation.last_sent_at is None
        assert invitation.expires_at - utcnow() > timedelta(days=6, hours=23)

    # GIVEN an expired invitation whose email was sent
    # WHEN it is renewed
    # THEN it is open again with a new token hash and counts as not sent
    def test_an_expired_invitation_is_reopened(self, make_invitation):
        invitation = make_invitation(
            last_sent_at=utcnow() - timedelta(days=8), expires_at=utcnow() - timedelta(days=1)
        )

        invitation.renew()

        assert invitation.is_open
        assert invitation.token_hash != hash_token("first-token")
        assert invitation.last_sent_at is None

    # GIVEN a declined invitation whose email could not be sent
    # WHEN it is renewed
    # THEN the change is refused, because the invitation is no longer open
    def test_an_answered_invitation_cannot_be_renewed(self, make_invitation):
        invitation = make_invitation(send_failed_at=utcnow())
        invitation.decline()

        with pytest.raises(InvalidStateError, match="no longer open"):
            invitation.renew()


# GIVEN an invitation whose email could not be sent
# WHEN a later send succeeds
# THEN the failure mark is gone, and the time of the send is set
def test_a_successful_send_clears_an_earlier_failure(invitation):
    invitation.mark_send_failed()
    failed_at = invitation.send_failed_at

    invitation.mark_sent()

    assert failed_at is not None
    assert (invitation.send_failed_at, invitation.last_sent_at is not None) == (None, True)
