from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.shared.domain.ids import HomeworkId, WorkspaceId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


def test_homework_update():
    homework = Homework(
        id=HomeworkId(uuid4()),
        workspace_id=WorkspaceId(uuid4()),
        title="Original Title",
        description="Original Desc",
    )

    new_due_date = datetime(2026, 12, 31, tzinfo=UTC)
    homework.update(
        title="New Title",
        description=None,
        due_date=new_due_date,
        status=HomeworkStatus.IN_PROGRESS,
    )

    assert homework.title == "New Title"
    assert homework.description == "Original Desc"
    assert homework.due_date == new_due_date
    assert homework.status == HomeworkStatus.IN_PROGRESS


def test_homework_equality():
    hw_id = HomeworkId(uuid4())
    hw1 = Homework(
        id=hw_id,
        workspace_id=WorkspaceId(uuid4()),
        title="Title",
        description="Desc",
    )
    hw2 = Homework(
        id=hw_id,
        workspace_id=WorkspaceId(uuid4()),
        title="Different",
        description="Different",
    )
    hw3 = Homework(
        id=HomeworkId(uuid4()),
        workspace_id=WorkspaceId(uuid4()),
        title="Title",
        description="Desc",
    )

    assert hw1 == hw2
    assert hw1 != hw3
    assert hw1 != "not a homework"
    assert hash(hw1) == hash(hw2)
    assert hash(hw1) != hash(hw3)


def test_rejects_a_due_date_without_a_timezone(make_homework):
    with pytest.raises(ValidationError):
        make_homework(due_date=datetime(2026, 12, 31, 18, 0))


def test_an_update_rejects_a_due_date_without_a_timezone(homework):
    with pytest.raises(ValidationError):
        homework.update(None, None, datetime(2026, 12, 31, 18, 0), None)
