from datetime import UTC, datetime
from decimal import Decimal

import pytest

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)


@pytest.fixture
def price() -> Money:
    return Money(amount=Decimal("120.00"), currency="PLN")


class TestCreate:
    def test_starts_active_and_empty(self, tutor_student):
        assert tutor_student.status is StudentStatus.ACTIVE
        assert tutor_student.is_active
        assert tutor_student.notes is None
        assert tutor_student.custom_lesson_price is None

    def test_generates_an_id(self, make_tutor_student):
        assert make_tutor_student().id != make_tutor_student().id

    def test_rejects_oversized_notes(self, tutor_id, student_id):
        with pytest.raises(ValueError, match="notes"):
            TutorStudent(tutor_id=tutor_id, student_id=student_id, notes="x" * 10_001)


class TestUpdate:
    def test_writes_the_notes_and_price(self, tutor_student, price):
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=price)

        assert tutor_student.notes == "Prefers evenings"
        assert tutor_student.custom_lesson_price == price

    def test_clears_what_is_left_out(self, tutor_student, price):
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=price)

        tutor_student.update(notes=None, custom_lesson_price=None)

        assert tutor_student.notes is None
        assert tutor_student.custom_lesson_price is None

    def test_bumps_the_update_timestamp(self, tutor_student):
        before = tutor_student.updated_at = PAST

        tutor_student.update(notes="Prefers evenings", custom_lesson_price=None)

        assert tutor_student.updated_at > before


class TestArchive:
    def test_moves_an_active_student_to_archived(self, tutor_student):
        tutor_student.archive()

        assert tutor_student.status is StudentStatus.ARCHIVED
        assert not tutor_student.is_active

    def test_bumps_the_update_timestamp(self, tutor_student):
        before = tutor_student.updated_at = PAST

        tutor_student.archive()

        assert tutor_student.updated_at > before

    def test_rejects_an_already_archived_student(self, tutor_student):
        tutor_student.archive()

        with pytest.raises(InvalidStateError, match="already archived"):
            tutor_student.archive()


class TestActivate:
    def test_moves_an_archived_student_back(self, tutor_student):
        tutor_student.archive()

        tutor_student.activate()

        assert tutor_student.status is StudentStatus.ACTIVE

    def test_rejects_an_already_active_student(self, tutor_student):
        with pytest.raises(InvalidStateError, match="already active"):
            tutor_student.activate()


class TestEquality:
    def test_compares_on_the_id_alone(self, tutor_student):
        same_id = tutor_student.model_copy(update={"notes": "Different"})

        assert same_id == tutor_student
        assert hash(same_id) == hash(tutor_student)

    def test_differs_from_another_student(self, tutor_student, make_tutor_student):
        assert tutor_student != make_tutor_student()

    def test_does_not_compare_to_other_types(self, tutor_student):
        assert tutor_student != "not a tutor student"
