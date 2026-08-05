from uuid import uuid4

import pytest

from lumen.shared.domain.ids import StudentId, TutorId, UserId
from lumen.workspace.domain.entities import Workspace, WorkspaceMembership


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
def make_workspace(tutor_id):
    def build(**overrides) -> Workspace:
        defaults = {"tutor_id": tutor_id, "name": "Math"}
        return Workspace(**(defaults | overrides))

    return build


@pytest.fixture
def workspace(make_workspace) -> Workspace:
    return make_workspace()


@pytest.fixture
def membership(workspace, student_id) -> WorkspaceMembership:
    return WorkspaceMembership(workspace_id=workspace.id, student_id=student_id)
