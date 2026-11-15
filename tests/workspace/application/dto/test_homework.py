from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.dto.homework import CreateHomeworkCommand, UpdateHomeworkCommand

NAIVE = datetime(2026, 11, 1, 9, 0)
AWARE = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)


def create(due_date: datetime) -> CreateHomeworkCommand:
    return CreateHomeworkCommand(
        workspace_id=WorkspaceId(uuid4()), title="Essay", description="Write it", due_date=due_date
    )


def test_create_rejects_a_naive_due_date():
    with pytest.raises(ValidationError, match="timezone"):
        create(NAIVE)


def test_create_accepts_an_aware_due_date():
    assert create(AWARE).due_date == AWARE


def test_update_rejects_a_naive_due_date():
    with pytest.raises(ValidationError, match="timezone"):
        UpdateHomeworkCommand(due_date=NAIVE)


def test_update_accepts_an_aware_due_date():
    assert UpdateHomeworkCommand(due_date=AWARE).due_date == AWARE
