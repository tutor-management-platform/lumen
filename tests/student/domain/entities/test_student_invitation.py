import hashlib
from datetime import timedelta
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.ids import UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.domain.entities import StudentInvitation, hash_token
from lumen.student.domain.enums import InvitationStatus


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
    def test_hash_token_is_the_sha256_hexdigest(self):
        assert hash_token("abc") == hashlib.sha256(b"abc").hexdigest()

    def test_issue_hands_out_no_token(self):
        invitation = StudentInvitation.issue(UserId(uuid4()), "anna@example.com")

        assert isinstance(invitation, StudentInvitation)
        assert len(invitation.token_hash) == 64

    def test_every_issue_stores_a_different_hash(self):
        tutor_id = UserId(uuid4())

        assert (
            StudentInvitation.issue(tutor_id, "anna@example.com").token_hash
            != StudentInvitation.issue(tutor_id, "anna@example.com").token_hash
        )

    def test_new_link_keeps_only_the_hash_of_the_token_it_hands_out(self, invitation):
        token = invitation.new_link()

        assert invitation.token_hash == hash_token(token)
        assert len(token) >= 43

    def test_new_link_retires_the_previous_token(self, invitation):
        first = invitation.new_link()

        second = invitation.new_link()

        assert second != first
        assert invitation.token_hash == hash_token(second)


class TestCreate:
    def test_issue_opens_a_pending_invitation_for_the_tutor(self):
        tutor_id = UserId(uuid4())

        invitation = StudentInvitation.issue(tutor_id, "Anna@Example.com")

        assert invitation.tutor_id == tutor_id
        assert invitation.email == "anna@example.com"
        assert invitation.status is InvitationStatus.PENDING

    def test_a_new_invitation_is_pending_for_seven_days(self, invitation):
        assert invitation.status is InvitationStatus.PENDING
        assert abs(invitation.expires_at - invitation.created_at - timedelta(days=7)) < timedelta(
            seconds=1
        )
        assert invitation.is_open
        assert not invitation.is_expired

    def test_an_invitation_past_its_expiry_is_expired(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        assert invitation.is_expired
        assert not invitation.is_open


class TestAnswer:
    @pytest.mark.parametrize(
        ("answer", "status"),
        [
            ("accept", InvitationStatus.ACCEPTED),
            ("decline", InvitationStatus.DECLINED),
            ("revoke", InvitationStatus.REVOKED),
        ],
    )
    def test_an_answer_closes_the_invitation(self, invitation, answer, status):
        getattr(invitation, answer)()

        assert invitation.status is status
        assert invitation.responded_at is not None
        assert not invitation.is_open

    @pytest.mark.parametrize("answer", ["accept", "decline", "revoke"])
    def test_an_answered_invitation_cannot_be_answered_again(self, invitation, answer):
        invitation.accept()

        with pytest.raises(InvalidStateError):
            getattr(invitation, answer)()

    def test_an_expired_invitation_cannot_be_accepted(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        with pytest.raises(InvalidStateError):
            invitation.accept()

    def test_an_expired_invitation_can_still_be_revoked(self, make_invitation):
        invitation = make_invitation(expires_at=utcnow() - timedelta(seconds=1))

        invitation.revoke()

        assert invitation.status is InvitationStatus.REVOKED


class TestRenew:
    @pytest.mark.parametrize(
        "delivery",
        [{}, {"last_sent_at": utcnow()}, {"last_sent_at": utcnow() - timedelta(days=1)}],
        ids=["queued", "just-sent", "sent-yesterday"],
    )
    def test_an_invitation_on_its_way_cannot_be_renewed(self, make_invitation, delivery):
        invitation = make_invitation(**delivery)

        with pytest.raises(InvalidStateError, match="already on its way"):
            invitation.renew()

    def test_a_failed_invitation_is_renewed_with_a_fresh_hash(self, make_invitation):
        invitation = make_invitation(
            send_failed_at=utcnow(), expires_at=utcnow() + timedelta(days=1)
        )

        invitation.renew()

        assert invitation.token_hash != hash_token("first-token")
        assert invitation.send_failed_at is None
        assert invitation.last_sent_at is None
        assert invitation.expires_at - utcnow() > timedelta(days=6, hours=23)

    def test_an_expired_invitation_is_reopened(self, make_invitation):
        invitation = make_invitation(
            last_sent_at=utcnow() - timedelta(days=8), expires_at=utcnow() - timedelta(days=1)
        )

        invitation.renew()

        assert invitation.is_open
        assert invitation.token_hash != hash_token("first-token")
        assert invitation.last_sent_at is None

    def test_an_answered_invitation_cannot_be_renewed(self, make_invitation):
        invitation = make_invitation(send_failed_at=utcnow())
        invitation.decline()

        with pytest.raises(InvalidStateError, match="no longer open"):
            invitation.renew()


class TestDelivery:
    def test_mark_sent_records_the_time(self, invitation):
        invitation.mark_sent()

        assert invitation.last_sent_at is not None

    def test_mark_sent_clears_a_previous_failure(self, invitation):
        invitation.mark_send_failed()
        invitation.mark_sent()

        assert invitation.send_failed_at is None

    def test_mark_send_failed_records_the_time(self, invitation):
        invitation.mark_send_failed()

        assert invitation.send_failed_at is not None
