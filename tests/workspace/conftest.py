from datetime import UTC, datetime
from uuid import uuid4

import pytest

from lumen.material.domain.entities import Material
from lumen.shared.domain.ids import UserId, WorkspaceId
from lumen.student.domain.entities import TutorStudent
from lumen.workspace.domain.entities import Workspace, WorkspaceMembership
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def student_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_student_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def roster_entry(tutor_id, student_id) -> TutorStudent:
    return TutorStudent(tutor_id=tutor_id, student_id=student_id)


@pytest.fixture
def other_roster_entry(tutor_id, other_student_id) -> TutorStudent:
    return TutorStudent(tutor_id=tutor_id, student_id=other_student_id)


@pytest.fixture
def make_material(tutor_id):
    def build(**overrides) -> Material:
        defaults = {
            "tutor_id": tutor_id,
            "title": "Present perfect",
            "file_name": "present-perfect.pdf",
            "mime_type": "application/pdf",
            "file_size_bytes": 24_576,
            "s3_object_key": "materials/ada/present-perfect.pdf",
        }
        return Material(**(defaults | overrides))

    return build


@pytest.fixture
def material(make_material) -> Material:
    return make_material()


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
def membership(workspace, roster_entry) -> WorkspaceMembership:
    return WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)


@pytest.fixture
def workspace_id() -> WorkspaceId:
    return WorkspaceId(uuid4())


@pytest.fixture
def make_homework(workspace_id):
    def build(**overrides) -> Homework:
        defaults = {
            "workspace_id": workspace_id,
            "title": "Math Homework",
            "description": "Solve equations",
            "due_date": datetime(2025, 1, 1, tzinfo=UTC),
            "status": HomeworkStatus.TODO,
        }
        return Homework(**(defaults | overrides))

    return build


@pytest.fixture
def homework(make_homework) -> Homework:
    return make_homework()
