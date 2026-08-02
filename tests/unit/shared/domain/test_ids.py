"""The identifiers carry no runtime behaviour — they are plain UUIDs.

Their whole point is the static check, so that is what is asserted here, by
running mypy over a snippet that mixes the types up on purpose.
"""

import subprocess
import sys
from uuid import UUID, uuid4

import pytest

from lumen.shared.domain.ids import (
    TutorId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)

UUID_IDS = [UserId, WorkspaceId, TutorStudentId, WorkspaceMembershipId]

SNIPPET = """
from uuid import uuid4
from lumen.shared.domain.ids import StudentId, TutorId, UserId, WorkspaceId


def needs_user(user_id: UserId) -> None: ...


needs_user(UserId(uuid4()))
needs_user(TutorId(UserId(uuid4())))
needs_user(WorkspaceId(uuid4()))
needs_user(uuid4())
needs_user(StudentId(UserId(uuid4())))
"""


@pytest.fixture(scope="module")
def mypy_errors(tmp_path_factory) -> dict[int, str]:
    """Line number -> mypy error, for the deliberately mistyped snippet."""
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

    def test_role_id_keeps_the_user_uuid(self):
        user_id = UserId(uuid4())

        assert TutorId(user_id) == user_id


class TestTypeChecking:
    @pytest.mark.parametrize("line", [9, 10, 14])
    def test_accepts_a_matching_id(self, mypy_errors, line):
        assert line not in mypy_errors

    def test_rejects_a_different_id_type(self, mypy_errors):
        assert "incompatible type" in mypy_errors[11]
        assert "WorkspaceId" in mypy_errors[11]

    def test_rejects_a_bare_uuid(self, mypy_errors):
        assert "incompatible type" in mypy_errors[12]
