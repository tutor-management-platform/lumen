from datetime import timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.student.domain.entities import StudentInvitation, hash_token
from lumen.student.domain.enums import InvitationStatus


@pytest.fixture
def make_invitation(tutor_id):
    def build(**overrides) -> StudentInvitation:
        defaults = {
            "tutor_id": tutor_id,
            "email": "anna@example.com",
            "token_hash": hash_token(str(overrides.get("email", "anna@example.com"))),
        }
        return StudentInvitation(**(defaults | overrides))

    return build


class TestSave:
    async def test_round_trips_an_invitation(self, invitations, make_invitation):
        invitation = make_invitation(
            last_sent_at=utcnow(), send_failed_at=utcnow() - timedelta(minutes=1)
        )

        await invitations.create(invitation)
        found = await invitations.get_by_id(invitation.id)

        assert found is not None
        assert found.model_dump() == invitation.model_dump()

    async def test_updates_an_invitation(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        invitation.revoke()
        await invitations.update(invitation)

        found = await invitations.get_by_id(invitation.id)
        assert found is not None
        assert found.status is InvitationStatus.REVOKED
        assert found.responded_at is not None

    async def test_get_by_id_reads_the_row_not_a_cached_copy(
        self, invitations, make_invitation, session
    ):
        invitation = make_invitation()
        await invitations.create(invitation)
        await invitations.get_by_id(invitation.id)
        await session.execute(
            sa.text("UPDATE student_invitation SET status = 'REVOKED' WHERE id = :id"),
            {"id": invitation.id},
        )

        fresh = await invitations.get_by_id(invitation.id)

        assert fresh is not None
        assert fresh.status is InvitationStatus.REVOKED

    async def test_an_unknown_id_is_none(self, invitations):
        assert await invitations.get_by_id(StudentInvitationId(uuid4())) is None


class TestLookups:
    async def test_finds_by_token_hash(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        found = await invitations.get_by_token_hash(invitation.token_hash)

        assert found == invitation
        assert await invitations.get_by_token_hash(hash_token("unknown")) is None

    async def test_get_pending_ignores_answered_invitations(self, invitations, make_invitation):
        invitation = make_invitation()
        invitation.decline()
        await invitations.create(invitation)

        assert await invitations.get_pending(invitation.tutor_id, "anna@example.com") is None

    async def test_get_pending_finds_the_open_invitation(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        assert await invitations.get_pending(invitation.tutor_id, "anna@example.com") == invitation


class TestUniqueness:
    async def test_a_second_pending_invitation_for_the_pair_is_refused(
        self, invitations, make_invitation, session
    ):
        await invitations.create(make_invitation())

        with pytest.raises(IntegrityError):
            await invitations.create(make_invitation(token_hash=hash_token("second")))
            await session.flush()

    async def test_an_answered_invitation_does_not_block_a_new_one(
        self, invitations, make_invitation, session
    ):
        answered = make_invitation()
        answered.decline()
        await invitations.create(answered)

        await invitations.create(make_invitation(token_hash=hash_token("second")))
        await session.flush()

        count = (
            await session.execute(sa.text("SELECT count(*) FROM student_invitation"))
        ).scalar_one()
        assert count == 2


class TestListing:
    async def test_lists_only_the_tutors_invitations_newest_first(
        self, invitations, make_invitation, stored_users
    ):
        other_tutor = UserId((await stored_users("other@lumen.io", Role.TUTOR)).id)
        older = make_invitation(email="old@example.com", created_at=utcnow() - timedelta(days=1))
        newer = make_invitation(email="new@example.com")
        foreign = make_invitation(tutor_id=other_tutor, email="foreign@example.com")
        for invitation in (older, newer, foreign):
            await invitations.create(invitation)

        listed = await invitations.list_by_tutor(older.tutor_id, None, limit=10, offset=0)

        assert listed == [newer, older]

    async def test_counts_and_filters_by_status(self, invitations, make_invitation):
        pending = make_invitation(email="pending@example.com")
        revoked = make_invitation(email="revoked@example.com")
        revoked.revoke()
        for invitation in (pending, revoked):
            await invitations.create(invitation)

        tutor = pending.tutor_id
        assert await invitations.count_by_tutor(tutor, None) == 2
        assert await invitations.count_by_tutor(tutor, InvitationStatus.PENDING) == 1
        assert await invitations.list_by_tutor(
            tutor, InvitationStatus.REVOKED, limit=10, offset=0
        ) == [revoked]
