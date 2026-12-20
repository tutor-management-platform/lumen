from datetime import UTC, datetime

import pytest

from lumen.core.errors import InvalidStateError
from lumen.student.domain.entities import TutorStudent
from lumen.student.domain.enums import StudentStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)


def test_rejects_oversized_notes(tutor_id, student_id):
    with pytest.raises(ValueError, match="notes"):
        TutorStudent(tutor_id=tutor_id, student_id=student_id, notes="x" * 10_001)


@pytest.mark.parametrize("change", ["update", "archive"])
def test_stamps_the_update_time(tutor_student, change):
    tutor_student.updated_at = PAST

    if change == "update":
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=None)
    else:
        tutor_student.archive()

    assert tutor_student.updated_at > PAST


class TestArchive:
    def test_moves_an_active_student_to_archived(self, tutor_student):
        tutor_student.archive()

        assert tutor_student.status is StudentStatus.ARCHIVED
        assert not tutor_student.is_active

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


def test_roster_entries_compare_and_hash_by_id_only(tutor_student, make_tutor_student):
    same_id = tutor_student.model_copy(update={"notes": "Different"})

    assert same_id == tutor_student
    assert hash(same_id) == hash(tutor_student)
    assert tutor_student != make_tutor_student()
    assert tutor_student != "not a tutor student"
