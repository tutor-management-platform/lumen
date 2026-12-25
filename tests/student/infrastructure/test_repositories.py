from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import StudentInvitationId, TutorStudentId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation, hash_token
from lumen.student.domain.student import StudentStatus, TutorStudent

PRICE = Money(amount=Decimal("120.00"), currency="PLN")


@pytest.fixture
def make_entry(tutor_id, student_id):
    def build(**overrides) -> TutorStudent:
        defaults = {"tutor_id": tutor_id, "student_id": student_id}
        return TutorStudent(**(defaults | overrides))

    return build


@pytest.fixture
async def stored_roster(roster, make_entry, stored_users):
    entries = []
    for index in range(3):
        other = await stored_users(f"student{index}@lumen.io", Role.STUDENT)
        entry = make_entry(student_id=UserId(other.id))
        if index == 0:
            entry.archive()
        await roster.create(entry)
        entries.append(entry)
    return entries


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


class TestSaveStudent:
    @pytest.mark.parametrize("filled", [True, False], ids=["every-field", "price-empty"])
    async def test_round_trips_an_entry(self, roster, make_entry, filled):
        entry = make_entry()
        if filled:
            entry.update(notes="Prefers evenings", custom_lesson_price=PRICE)
            entry.archive()

        await roster.create(entry)

        assert (await roster.get_by_id(entry.id)).model_dump() == entry.model_dump()

    async def test_updates_an_existing_entry_instead_of_inserting(
        self, roster, make_entry, tutor_id
    ):
        entry = make_entry()
        await roster.create(entry)

        entry.update(notes="Second pass", custom_lesson_price=None)
        await roster.update(entry)

        assert (await roster.get_by_id(entry.id)).notes == "Second pass"
        assert await roster.count_by_tutor(tutor_id, None) == 1

    async def test_answers_none_for_an_unknown_id(self, roster):
        assert await roster.get_by_id(TutorStudentId(uuid4())) is None


class TestGetStudentForTutor:
    async def test_finds_the_requested_entry(self, roster, stored_roster, tutor_id):
        for entry in stored_roster:
            assert await roster.get_for_tutor(tutor_id, entry.id) == entry

    async def test_answers_the_same_for_a_missing_and_a_foreign_entry(
        self, roster, make_entry, other_tutor_id
    ):
        entry = make_entry()
        with pytest.raises(ResourceNotFoundError) as missing:
            await roster.get_for_tutor(other_tutor_id, entry.id)
        await roster.create(entry)
        with pytest.raises(ResourceNotFoundError) as foreign:
            await roster.get_for_tutor(other_tutor_id, entry.id)

        assert str(missing.value) == str(foreign.value) == f"TutorStudent not found: {entry.id}"


class TestExists:
    async def test_finds_a_stored_pairing(self, roster, make_entry, tutor_id, student_id):
        await roster.create(make_entry())

        assert await roster.exists(tutor_id=tutor_id, student_id=student_id) is True

    async def test_rejects_an_unknown_pairing(self, roster, tutor_id, student_id):
        assert await roster.exists(tutor_id=tutor_id, student_id=student_id) is False

    async def test_does_not_leak_across_tutors(self, roster, make_entry, student_id):
        await roster.create(make_entry())

        assert await roster.exists(tutor_id=student_id, student_id=student_id) is False


class TestListByTutor:
    async def test_returns_everything_without_a_filter(self, roster, stored_roster, tutor_id):
        assert len(await roster.list_by_tutor(tutor_id, None, 20, 0)) == 3

    async def test_filters_by_status(self, roster, stored_roster, tutor_id):
        active = await roster.list_by_tutor(tutor_id, StudentStatus.ACTIVE, 20, 0)
        archived = await roster.list_by_tutor(tutor_id, StudentStatus.ARCHIVED, 20, 0)

        assert len(active) == 2
        assert len(archived) == 1

    async def test_orders_by_newest_first(self, roster, stored_roster, tutor_id):
        listed = await roster.list_by_tutor(tutor_id, None, 20, 0)

        assert [entry.created_at for entry in listed] == sorted(
            (entry.created_at for entry in listed), reverse=True
        )

    async def test_applies_the_limit_and_offset(self, roster, stored_roster, tutor_id):
        page = await roster.list_by_tutor(tutor_id, None, 2, 0)
        rest = await roster.list_by_tutor(tutor_id, None, 2, 2)

        assert len(page) == 2
        assert len(rest) == 1

    async def test_ignores_another_tutor(self, roster, stored_roster, student_id):
        assert await roster.list_by_tutor(student_id, None, 20, 0) == []


class TestCountByTutor:
    async def test_counts_the_matching_rows(self, roster, make_entry, tutor_id):
        empty = await roster.count_by_tutor(tutor_id, None)
        await roster.create(make_entry())

        assert empty == 0
        assert await roster.count_by_tutor(tutor_id, None) == 1
        assert await roster.count_by_tutor(tutor_id, StudentStatus.ACTIVE) == 1
        assert await roster.count_by_tutor(tutor_id, StudentStatus.ARCHIVED) == 0

    async def test_ignores_the_paging_window(self, roster, stored_roster, tutor_id):
        assert await roster.count_by_tutor(tutor_id, None) == 3


class TestListIdsByStudent:
    @pytest.fixture
    async def second_tutor_id(self, stored_users) -> UserId:
        return UserId((await stored_users("second-tutor@lumen.io", Role.TUTOR)).id)

    async def test_lists_the_entries_of_the_student_with_every_tutor(
        self, roster, make_entry, second_tutor_id, student_id
    ):
        first = make_entry()
        second = make_entry(tutor_id=second_tutor_id)
        for entry in (first, second):
            await roster.create(entry)

        assert set(await roster.list_ids_by_student(student_id, None)) == {first.id, second.id}

    async def test_filters_by_status(self, roster, make_entry, second_tutor_id, student_id):
        active = make_entry()
        archived = make_entry(tutor_id=second_tutor_id)
        archived.archive()
        for entry in (active, archived):
            await roster.create(entry)

        assert await roster.list_ids_by_student(student_id, StudentStatus.ACTIVE) == [active.id]
        assert await roster.list_ids_by_student(student_id, StudentStatus.ARCHIVED) == [archived.id]

    async def test_ignores_another_student(self, roster, make_entry, stored_roster):
        await roster.create(make_entry())

        assert await roster.list_ids_by_student(UserId(uuid4()), None) == []


class TestCascade:
    async def test_drops_the_row_with_the_student(self, roster, make_entry, session, student_id):
        entry = make_entry()
        await roster.create(entry)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await roster.get_by_id(entry.id) is None


class TestSaveInvitation:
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


class TestGetInvitationForTutor:
    async def test_finds_the_requested_invitation(self, invitations, make_invitation, tutor_id):
        requested = make_invitation()
        other = make_invitation(email="other@example.com")
        for invitation in (other, requested):
            await invitations.create(invitation)

        assert await invitations.get_for_tutor(tutor_id, requested.id) == requested

    async def test_answers_the_same_for_a_missing_and_a_foreign_invitation(
        self, invitations, make_invitation, other_tutor_id
    ):
        invitation = make_invitation()
        with pytest.raises(ResourceNotFoundError) as missing:
            await invitations.get_for_tutor(other_tutor_id, invitation.id)
        await invitations.create(invitation)
        with pytest.raises(ResourceNotFoundError) as foreign:
            await invitations.get_for_tutor(other_tutor_id, invitation.id)

        assert (
            str(missing.value)
            == str(foreign.value)
            == f"StudentInvitation not found: {invitation.id}"
        )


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
