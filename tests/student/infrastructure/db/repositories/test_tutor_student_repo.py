from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa

from lumen.identity.domain.enums import Role
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus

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


class TestSave:
    async def test_round_trips_a_new_entry(self, roster, make_entry):
        entry = make_entry()

        await roster.create(entry)

        assert await roster.get_by_id(entry.id) == entry

    async def test_round_trips_every_field(self, roster, make_entry):
        entry = make_entry()
        entry.update(notes="Prefers evenings", custom_lesson_price=PRICE)
        entry.archive()

        await roster.create(entry)
        loaded = await roster.get_by_id(entry.id)

        assert loaded.notes == "Prefers evenings"
        assert loaded.custom_lesson_price == PRICE
        assert loaded.status is StudentStatus.ARCHIVED

    async def test_keeps_a_missing_price_empty(self, roster, make_entry):
        entry = make_entry()

        await roster.create(entry)

        assert (await roster.get_by_id(entry.id)).custom_lesson_price is None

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
        await roster.create(make_entry())

        assert await roster.count_by_tutor(tutor_id, None) == 1
        assert await roster.count_by_tutor(tutor_id, StudentStatus.ACTIVE) == 1
        assert await roster.count_by_tutor(tutor_id, StudentStatus.ARCHIVED) == 0

    async def test_counts_zero_for_an_empty_roster(self, roster, tutor_id):
        assert await roster.count_by_tutor(tutor_id, None) == 0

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
