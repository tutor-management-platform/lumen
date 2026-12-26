from datetime import UTC, datetime

import pytest

from lumen.shared.errors import InvalidStateError
from lumen.student.domain.student import StudentStatus, TutorStudent

PAST = datetime(2020, 1, 1, tzinfo=UTC)


# GIVEN notes longer than 10,000 characters
# WHEN a roster entry is created with them
# THEN the notes are refused
def test_rejects_oversized_notes(tutor_id, student_id):
    with pytest.raises(ValueError, match="notes"):
        TutorStudent(tutor_id=tutor_id, student_id=student_id, notes="x" * 10_001)


# GIVEN a roster entry that was changed long ago
# WHEN it is updated or archived
# THEN it has a new time of the last change
@pytest.mark.parametrize("change", ["update", "archive"])
def test_stamps_the_update_time(tutor_student, change):
    tutor_student.updated_at = PAST

    if change == "update":
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=None)
    else:
        tutor_student.archive()

    assert tutor_student.updated_at > PAST


class TestArchive:
    # GIVEN an active student
    # WHEN the student is archived
    # THEN the entry is archived and no longer active
    def test_moves_an_active_student_to_archived(self, tutor_student):
        tutor_student.archive()

        assert tutor_student.status is StudentStatus.ARCHIVED
        assert not tutor_student.is_active

    # GIVEN an archived student
    # WHEN the student is archived again
    # THEN the change is refused
    def test_rejects_an_already_archived_student(self, tutor_student):
        tutor_student.archive()

        with pytest.raises(InvalidStateError, match="already archived"):
            tutor_student.archive()


class TestActivate:
    # GIVEN an archived student
    # WHEN the student is activated
    # THEN the entry is active again
    def test_moves_an_archived_student_back(self, tutor_student):
        tutor_student.archive()

        tutor_student.activate()

        assert tutor_student.status is StudentStatus.ACTIVE

    # GIVEN an active student
    # WHEN the student is activated again
    # THEN the change is refused
    def test_rejects_an_already_active_student(self, tutor_student):
        with pytest.raises(InvalidStateError, match="already active"):
            tutor_student.activate()


# GIVEN two copies of one roster entry with different notes and one more entry
# WHEN they are compared
# THEN the copies are equal and have the same hash, and the other entry is different
def test_roster_entries_compare_and_hash_by_id_only(tutor_student, make_tutor_student):
    same_id = tutor_student.model_copy(update={"notes": "Different"})

    assert same_id == tutor_student
    assert hash(same_id) == hash(tutor_student)
    assert tutor_student != make_tutor_student()
    assert tutor_student != "not a tutor student"
