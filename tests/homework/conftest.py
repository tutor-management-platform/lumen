from datetime import datetime, timezone
from uuid import uuid4

import pytest

from lumen.homework.domain.entities.homework import Homework
from lumen.homework.domain.enums import HomeworkStatus
from lumen.shared.domain.ids import WorkspaceId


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
            "due_date": datetime(2025, 1, 1, tzinfo=timezone.utc),
            "status": HomeworkStatus.ACTIVE,
        }
        return Homework(**(defaults | overrides))

    return build


@pytest.fixture
def homework(make_homework) -> Homework:
    return make_homework()
