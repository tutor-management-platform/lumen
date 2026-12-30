from datetime import UTC, datetime
from uuid import uuid4

import pytest

from lumen.scheduling.domain.lesson import Lesson, LessonDetails
from lumen.shared.domain.ids import UserId
from lumen.workspace.domain.workspace import Workspace


@pytest.fixture
def tutor_id() -> UserId:
    return UserId(uuid4())


@pytest.fixture
def workspace(tutor_id) -> Workspace:
    return Workspace(tutor_id=tutor_id, name="Math")


@pytest.fixture
def make_lesson(tutor_id):
    def build(**overrides) -> Lesson:
        details = {
            name: overrides.pop(name)
            for name in overrides.keys() & LessonDetails.model_fields.keys()
        }
        defaults = {
            "tutor_id": tutor_id,
            "scheduled_start": datetime(2026, 9, 1, 17, 0, tzinfo=UTC),
            "details": LessonDetails(**({"duration_minutes": 60} | details)),
        }
        return Lesson(**(defaults | overrides))

    return build


@pytest.fixture
def lesson(make_lesson) -> Lesson:
    return make_lesson()
