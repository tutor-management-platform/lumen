from uuid import uuid4

import pytest

from lumen.shared.domain.ids import StudentId, TutorId, UserId
from lumen.student.domain.entities import TutorStudent


@pytest.fixture
def tutor_id() -> TutorId:
    return TutorId(UserId(uuid4()))


@pytest.fixture
def other_tutor_id() -> TutorId:
    return TutorId(UserId(uuid4()))


@pytest.fixture
def student_id() -> StudentId:
    return StudentId(UserId(uuid4()))


@pytest.fixture
def other_student_id() -> StudentId:
    return StudentId(UserId(uuid4()))


@pytest.fixture
def make_tutor_student(tutor_id, student_id):
    def build(**overrides) -> TutorStudent:
        defaults = {"tutor_id": tutor_id, "student_id": student_id}
        return TutorStudent(**(defaults | overrides))

    return build


@pytest.fixture
def tutor_student(make_tutor_student) -> TutorStudent:
    return make_tutor_student()
