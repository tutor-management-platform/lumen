from datetime import UTC, datetime
from uuid import uuid4

import pytest

from lumen.scheduling.domain.entities import Lesson
from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.entities import Workspace


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def other_tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def workspace(tutor_id) -> Workspace:
    return Workspace(tutor_id=tutor_id, name="Math")


@pytest.fixture
def make_lesson(tutor_id):
    def build(**overrides) -> Lesson:
        defaults = {
            "tutor_id": tutor_id,
            "scheduled_start": datetime(2026, 9, 1, 17, 0, tzinfo=UTC),
            "duration_minutes": 60,
        }
        return Lesson(**(defaults | overrides))

    return build


@pytest.fixture
def lesson(make_lesson) -> Lesson:
    return make_lesson()
