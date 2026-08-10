import subprocess
import sys
from uuid import UUID, uuid4

import pytest

from lumen.shared.domain.ids import (
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)

UUID_IDS = [UserId, WorkspaceId, TutorStudentId, WorkspaceMembershipId]

SNIPPET = """
from uuid import uuid4
from lumen.shared.domain.ids import UserId, WorkspaceId


def needs_user(user_id: UserId) -> None: ...


needs_user(UserId(uuid4()))
needs_user(WorkspaceId(uuid4()))
needs_user(uuid4())
"""


@pytest.fixture(scope="module")
def mypy_errors(tmp_path_factory) -> dict[int, str]:
    snippet = tmp_path_factory.mktemp("typing") / "ids_snippet.py"
    snippet.write_text(SNIPPET)

    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "mypy", "--no-incremental", str(snippet)],
        capture_output=True,
        text=True,
        check=False,
    )

    return {
        int(line.split(":")[1]): line for line in result.stdout.splitlines() if ": error:" in line
    }


class TestRuntime:
    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_is_a_plain_uuid(self, id_type):
        assert isinstance(id_type(uuid4()), UUID)


class TestTypeChecking:
    def test_accepts_a_matching_id(self, mypy_errors):
        assert 9 not in mypy_errors

    def test_rejects_a_different_id_type(self, mypy_errors):
        assert "incompatible type" in mypy_errors[10]
        assert "WorkspaceId" in mypy_errors[10]

    def test_rejects_a_bare_uuid(self, mypy_errors):
        assert "incompatible type" in mypy_errors[11]
