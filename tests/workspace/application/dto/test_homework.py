from uuid import uuid4

import pytest
from pydantic import ValidationError

from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.application.dto.homework import CreateHomeworkCommand, UpdateHomeworkCommand


def create(title: str) -> CreateHomeworkCommand:
    return CreateHomeworkCommand(
        workspace_id=WorkspaceId(uuid4()), title=title, description="Write it"
    )


@pytest.mark.parametrize("title", ["", "   ", "x" * 256], ids=["empty", "blank", "too-long"])
def test_rejects_an_unusable_title(title):
    with pytest.raises(ValidationError):
        create(title)
    with pytest.raises(ValidationError):
        UpdateHomeworkCommand(title=title)


def test_trims_the_title():
    assert create("  Essay ").title == "Essay"
