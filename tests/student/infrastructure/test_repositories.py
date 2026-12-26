from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError

from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import StudentInvitationId, UserId
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation, hash_token
from lumen.student.domain.student import StudentStatus, TutorStudent

PRICE = Money(amount=Decimal("120.00"), currency="PLN")
FIRST_PAGE = PageRequest(page=0, size=10)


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
    # GIVEN an entry with every field filled, or one without notes and a price
    # WHEN it is stored and read back
    # THEN the stored entry has the same values
    @pytest.mark.parametrize("filled", [True, False], ids=["every-field", "price-empty"])
    async def test_round_trips_an_entry(self, roster, make_entry, tutor_id, filled):
        entry = make_entry()
        if filled:
            entry.update(notes="Prefers evenings", custom_lesson_price=PRICE)
            entry.archive()

        await roster.create(entry)

        stored = await roster.get_for_tutor(tutor_id, entry.id)
        assert stored.model_dump() == entry.model_dump()

    # GIVEN a stored entry
    # WHEN its notes are changed and updated
    # THEN the new notes are read back, and there is still one entry
    async def test_updates_an_existing_entry_instead_of_inserting(
        self, roster, make_entry, tutor_id
    ):
        entry = make_entry()
        await roster.create(entry)

        entry.update(notes="Second pass", custom_lesson_price=None)
        await roster.update(entry)

        assert (await roster.get_for_tutor(tutor_id, entry.id)).notes == "Second pass"
        assert (await roster.list_for_tutor(tutor_id, None, FIRST_PAGE)).total == 1


class TestGetStudentForTutor:
    # GIVEN three stored entries of the tutor
    # WHEN each of them is read by id
    # THEN the requested entry is returned each time
    async def test_finds_the_requested_entry(self, roster, stored_roster, tutor_id):
        for entry in stored_roster:
            assert await roster.get_for_tutor(tutor_id, entry.id) == entry

    # GIVEN an entry of the tutor, first not stored and then stored
    # WHEN another tutor reads it by id
    # THEN both answers are the same "not found" error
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
    # GIVEN a stored entry of the tutor with the student
    # WHEN the pair of the tutor and the student is checked
    # THEN the pair exists
    async def test_finds_a_stored_pairing(self, roster, make_entry, tutor_id, student_id):
        await roster.create(make_entry())

        assert await roster.exists(tutor_id=tutor_id, student_id=student_id) is True

    # GIVEN a tutor and a student without an entry
    # WHEN the pair of the tutor and the student is checked
    # THEN the pair does not exist
    async def test_rejects_an_unknown_pairing(self, roster, tutor_id, student_id):
        assert await roster.exists(tutor_id=tutor_id, student_id=student_id) is False

    # GIVEN a stored entry of the tutor with the student
    # WHEN the same student is checked with a different tutor id
    # THEN the pair does not exist
    async def test_does_not_leak_across_tutors(self, roster, make_entry, student_id):
        await roster.create(make_entry())

        assert await roster.exists(tutor_id=student_id, student_id=student_id) is False


class TestListStudentsForTutor:
    # GIVEN one archived and two active students of the tutor
    # WHEN the students are listed without a status and with each of them
    # THEN each list has only the matching entries and their total
    async def test_filters_by_status(self, roster, stored_roster, tutor_id):
        archived, *active = stored_roster

        found = {
            status: await roster.list_for_tutor(tutor_id, status, FIRST_PAGE)
            for status in (None, StudentStatus.ACTIVE, StudentStatus.ARCHIVED)
        }

        assert found == {
            None: Page(items=[*reversed(active), archived], total=3),
            StudentStatus.ACTIVE: Page(items=[*reversed(active)], total=2),
            StudentStatus.ARCHIVED: Page(items=[archived], total=1),
        }

    # GIVEN three new entries and one from yesterday that is stored last
    # WHEN the students are listed
    # THEN the newest entries come first, and the one from yesterday is the last
    async def test_orders_by_newest_first(self, roster, make_entry, stored_roster, tutor_id):
        oldest = make_entry(created_at=utcnow() - timedelta(days=1))
        await roster.create(oldest)

        page = await roster.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page == Page(items=[*reversed(stored_roster), oldest], total=4)

    # GIVEN three entries of the tutor and an entry of another tutor
    # WHEN the tutor lists the students
    # THEN only the own entries are returned
    async def test_leaves_out_the_entries_of_another_tutor(
        self, roster, make_entry, stored_roster, stored_users, tutor_id
    ):
        other_tutor = UserId((await stored_users("other@lumen.io", Role.TUTOR)).id)
        await roster.create(make_entry(tutor_id=other_tutor))

        page = await roster.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page == Page(items=[*reversed(stored_roster)], total=3)

    # GIVEN five entries created at the same moment
    # WHEN they are read in pages of two
    # THEN every entry comes exactly once, and each page has the total of five
    async def test_pages_through_entries_created_at_the_same_moment(
        self, roster, make_entry, stored_users, tutor_id
    ):
        now = utcnow()
        students = [await stored_users(f"student{n}@lumen.io", Role.STUDENT) for n in range(5)]
        stored = [make_entry(student_id=UserId(user.id), created_at=now) for user in students]
        for entry in stored[::2] + stored[1::2]:
            await roster.create(entry)

        pages = [
            await roster.list_for_tutor(tutor_id, None, PageRequest(page=number, size=2))
            for number in range(3)
        ]

        assert [item.id for page in pages for item in page.items] == sorted(
            (entry.id for entry in stored), reverse=True
        )
        assert [page.total for page in pages] == [5, 5, 5]


class TestListIdsByStudent:
    @pytest.fixture
    async def second_tutor_id(self, stored_users) -> UserId:
        return UserId((await stored_users("second-tutor@lumen.io", Role.TUTOR)).id)

    # GIVEN a student in the rosters of two tutors
    # WHEN the ids of the entries of the student are listed
    # THEN the entries with both tutors are returned
    async def test_lists_the_entries_of_the_student_with_every_tutor(
        self, roster, make_entry, second_tutor_id, student_id
    ):
        first = make_entry()
        second = make_entry(tutor_id=second_tutor_id)
        for entry in (first, second):
            await roster.create(entry)

        assert set(await roster.list_ids_by_student(student_id, None)) == {first.id, second.id}

    # GIVEN a student who is active with one tutor and archived with another
    # WHEN the ids of the entries are listed by status
    # THEN each status returns only its own entry
    async def test_filters_by_status(self, roster, make_entry, second_tutor_id, student_id):
        active = make_entry()
        archived = make_entry(tutor_id=second_tutor_id)
        archived.archive()
        for entry in (active, archived):
            await roster.create(entry)

        assert await roster.list_ids_by_student(student_id, StudentStatus.ACTIVE) == [active.id]
        assert await roster.list_ids_by_student(student_id, StudentStatus.ARCHIVED) == [archived.id]

    # GIVEN stored entries of several students
    # WHEN the ids are listed for a student without entries
    # THEN the list is empty
    async def test_ignores_another_student(self, roster, make_entry, stored_roster):
        await roster.create(make_entry())

        assert await roster.list_ids_by_student(UserId(uuid4()), None) == []


class TestCascade:
    # GIVEN a stored entry of the tutor with the student
    # WHEN the user of the student is deleted in the database
    # THEN the entry is removed too
    async def test_drops_the_row_with_the_student(
        self, roster, make_entry, session, tutor_id, student_id
    ):
        entry = make_entry()
        await roster.create(entry)

        await session.execute(
            sa.text('DELETE FROM "user" WHERE id = :id'), {"id": UserId(student_id)}
        )

        assert await roster.exists(tutor_id=tutor_id, student_id=student_id) is False


class TestSaveInvitation:
    # GIVEN an invitation with the times of a send and of a failure
    # WHEN it is stored and read back
    # THEN the stored invitation has the same values
    async def test_round_trips_an_invitation(self, invitations, make_invitation):
        invitation = make_invitation(
            last_sent_at=utcnow(), send_failed_at=utcnow() - timedelta(minutes=1)
        )

        await invitations.create(invitation)
        found = await invitations.get_by_id(invitation.id)

        assert found is not None
        assert found.model_dump() == invitation.model_dump()

    # GIVEN a stored pending invitation
    # WHEN it is revoked and updated
    # THEN the status and the time of the answer are read back
    async def test_updates_an_invitation(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        invitation.revoke()
        await invitations.update(invitation)

        found = await invitations.get_by_id(invitation.id)
        assert found is not None
        assert found.status is InvitationStatus.REVOKED
        assert found.responded_at is not None

    # GIVEN a pending invitation renewed after a send had read it
    # WHEN that send is recorded
    # THEN the row has the new link and the time of the send and keeps the new expiry
    async def test_records_a_send_without_touching_the_rest_of_the_row(
        self, invitations, make_invitation
    ):
        sending = make_invitation()
        await invitations.create(sending)
        renewed = sending.model_copy(update={"expires_at": utcnow() + timedelta(days=30)})
        await invitations.update(renewed)

        sending.new_link()
        sending.mark_sent()
        await invitations.record_send_if_pending(sending)

        found = await invitations.get_by_id(sending.id)
        assert found is not None
        assert found.model_dump() == sending.model_dump() | {"expires_at": renewed.expires_at}

    # GIVEN an invitation accepted, declined or revoked after a send had read it
    # WHEN that send is recorded
    # THEN the row stays as the answer left it
    @pytest.mark.parametrize("answer", ["accept", "decline", "revoke"])
    async def test_does_not_record_a_send_of_an_answered_invitation(
        self, invitations, make_invitation, answer
    ):
        sending = make_invitation()
        await invitations.create(sending)
        answered = sending.model_copy()
        getattr(answered, answer)()
        await invitations.update(answered)

        sending.new_link()
        sending.mark_sent()
        await invitations.record_send_if_pending(sending)

        found = await invitations.get_by_id(sending.id)
        assert found is not None
        assert found.model_dump() == answered.model_dump()

    # GIVEN an invitation that was already read in this session
    # WHEN its status is changed directly in the database and it is read again
    # THEN the new status is returned, not the cached one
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

    # GIVEN an id that belongs to no invitation
    # WHEN it is read
    # THEN nothing is returned
    async def test_an_unknown_id_is_none(self, invitations):
        assert await invitations.get_by_id(StudentInvitationId(uuid4())) is None


class TestGetInvitationForTutor:
    # GIVEN two stored invitations of the tutor
    # WHEN one of them is read by id
    # THEN this invitation is returned
    async def test_finds_the_requested_invitation(self, invitations, make_invitation, tutor_id):
        requested = make_invitation()
        other = make_invitation(email="other@example.com")
        for invitation in (other, requested):
            await invitations.create(invitation)

        assert await invitations.get_for_tutor(tutor_id, requested.id) == requested

    # GIVEN an invitation of the tutor, first not stored and then stored
    # WHEN another tutor reads it by id
    # THEN both answers are the same "not found" error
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
    # GIVEN a stored invitation
    # WHEN invitations are looked up by its token hash and by an unknown one
    # THEN the first lookup finds it, and the second finds nothing
    async def test_finds_by_token_hash(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        found = await invitations.get_by_token_hash(invitation.token_hash)

        assert found == invitation
        assert await invitations.get_by_token_hash(hash_token("unknown")) is None

    # GIVEN a declined invitation for an address
    # WHEN the pending invitation for this address is looked up
    # THEN nothing is found
    async def test_get_pending_ignores_answered_invitations(self, invitations, make_invitation):
        invitation = make_invitation()
        invitation.decline()
        await invitations.create(invitation)

        assert await invitations.get_pending(invitation.tutor_id, "anna@example.com") is None

    # GIVEN a pending invitation for an address
    # WHEN the pending invitation for this address is looked up
    # THEN it is found
    async def test_get_pending_finds_the_open_invitation(self, invitations, make_invitation):
        invitation = make_invitation()
        await invitations.create(invitation)

        assert await invitations.get_pending(invitation.tutor_id, "anna@example.com") == invitation


class TestUniqueness:
    # GIVEN a pending invitation of the tutor for an address
    # WHEN a second pending one is stored for the same address
    # THEN the database refuses it
    async def test_a_second_pending_invitation_for_the_pair_is_refused(
        self, invitations, make_invitation, session
    ):
        await invitations.create(make_invitation())

        with pytest.raises(IntegrityError):
            await invitations.create(make_invitation(token_hash=hash_token("second")))
            await session.flush()

    # GIVEN a declined invitation of the tutor for an address
    # WHEN a new invitation is stored for the same address
    # THEN the database accepts it, and both are kept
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


class TestListInvitationsForTutor:
    # GIVEN a new and an old invitation of the tutor and one of another tutor
    # WHEN the tutor lists the invitations
    # THEN only the own ones are returned, the newer one first
    async def test_lists_only_the_tutors_invitations_newest_first(
        self, invitations, make_invitation, stored_users, tutor_id
    ):
        other_tutor = UserId((await stored_users("other@lumen.io", Role.TUTOR)).id)
        newer = make_invitation(email="new@example.com")
        older = make_invitation(email="old@example.com", created_at=utcnow() - timedelta(days=1))
        foreign = make_invitation(tutor_id=other_tutor, email="foreign@example.com")
        for invitation in (newer, older, foreign):
            await invitations.create(invitation)

        page = await invitations.list_for_tutor(tutor_id, None, FIRST_PAGE)

        assert page == Page(items=[newer, older], total=2)

    # GIVEN a pending and a revoked invitation of the tutor
    # WHEN the invitations are listed by status
    # THEN each status returns only its own invitation
    async def test_filters_by_status(self, invitations, make_invitation, tutor_id):
        pending = make_invitation(email="pending@example.com")
        revoked = make_invitation(email="revoked@example.com")
        revoked.revoke()
        for invitation in (pending, revoked):
            await invitations.create(invitation)

        found = {
            status: await invitations.list_for_tutor(tutor_id, status, FIRST_PAGE)
            for status in (InvitationStatus.PENDING, InvitationStatus.REVOKED)
        }

        assert found == {
            InvitationStatus.PENDING: Page(items=[pending], total=1),
            InvitationStatus.REVOKED: Page(items=[revoked], total=1),
        }

    # GIVEN five invitations created at the same moment
    # WHEN they are read in pages of two
    # THEN every invitation comes exactly once, and each page has the total of five
    async def test_pages_through_invitations_created_at_the_same_moment(
        self, invitations, make_invitation, tutor_id
    ):
        now = utcnow()
        stored = [make_invitation(email=f"anna{n}@example.com", created_at=now) for n in range(5)]
        for invitation in stored[::2] + stored[1::2]:
            await invitations.create(invitation)

        pages = [
            await invitations.list_for_tutor(tutor_id, None, PageRequest(page=number, size=2))
            for number in range(3)
        ]

        assert [item.id for page in pages for item in page.items] == sorted(
            (invitation.id for invitation in stored), reverse=True
        )
        assert [page.total for page in pages] == [5, 5, 5]
