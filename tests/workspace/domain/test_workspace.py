from datetime import UTC, datetime
from decimal import Decimal

import pytest

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership, WorkspaceStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)

PRICE = Money(amount=Decimal("150.00"), currency="PLN")

UNUSABLE_NAMES = pytest.mark.parametrize(
    "name", ["", "   ", "x" * 256], ids=["empty", "blank", "too-long"]
)


class TestCreate:
    def test_starts_active(self, workspace):
        assert workspace.status is WorkspaceStatus.ACTIVE
        assert workspace.is_active

    def test_strips_the_name(self, make_workspace):
        assert make_workspace(name="  Math  ").name == "Math"

    @UNUSABLE_NAMES
    def test_rejects_an_unusable_name(self, tutor_id, name):
        with pytest.raises(ValueError, match="name"):
            Workspace(tutor_id=tutor_id, name=name)


class TestUpdate:
    def test_writes_every_field_and_strips_the_name(self, workspace):
        workspace.update(name="  Physics  ", description="Evening group", lesson_price=PRICE)

        assert (workspace.name, workspace.description, workspace.lesson_price) == (
            "Physics",
            "Evening group",
            PRICE,
        )

    @UNUSABLE_NAMES
    def test_rejects_an_unusable_name(self, workspace, name):
        with pytest.raises(ValueError, match="name"):
            workspace.update(name=name, description=None, lesson_price=None)


class TestArchive:
    def test_moves_an_active_workspace_to_archived(self, workspace):
        workspace.archive()

        assert workspace.status is WorkspaceStatus.ARCHIVED
        assert not workspace.is_active

    def test_rejects_an_already_archived_workspace(self, workspace):
        workspace.archive()

        with pytest.raises(InvalidStateError, match="already archived"):
            workspace.archive()


class TestActivate:
    def test_moves_an_archived_workspace_back(self, workspace):
        workspace.archive()

        workspace.activate()

        assert workspace.status is WorkspaceStatus.ACTIVE

    def test_rejects_an_already_active_workspace(self, workspace):
        with pytest.raises(InvalidStateError, match="already active"):
            workspace.activate()


@pytest.mark.parametrize(
    ("status", "change"),
    [
        (
            WorkspaceStatus.ACTIVE,
            lambda w: w.update(name="Physics", description=None, lesson_price=None),
        ),
        (WorkspaceStatus.ACTIVE, lambda w: w.archive()),
        (WorkspaceStatus.ARCHIVED, lambda w: w.activate()),
    ],
    ids=["update", "archive", "activate"],
)
def test_stamps_the_update_time(workspace, status, change):
    workspace.status = status
    workspace.updated_at = PAST

    change(workspace)

    assert workspace.updated_at > PAST


class TestWorkspaceEquality:
    def test_compares_and_hashes_on_the_id_alone(self, workspace, make_workspace):
        same_id = workspace.model_copy(update={"name": "Physics"})

        assert (same_id, hash(same_id)) == (workspace, hash(workspace))
        assert workspace != make_workspace()
        assert workspace != "not a workspace"


class TestRemove:
    def test_stamps_the_removal_time(self, membership):
        before = utcnow()

        membership.remove()

        assert membership.removed_at is not None
        assert before <= membership.removed_at <= utcnow()


class TestMembershipEquality:
    def test_compares_and_hashes_on_the_id_alone(self, membership, other_roster_entry):
        same_id = membership.model_copy(update={"tutor_student_id": other_roster_entry.id})
        other = WorkspaceMembership(
            workspace_id=membership.workspace_id, tutor_student_id=membership.tutor_student_id
        )

        assert (same_id, hash(same_id)) == (membership, hash(membership))
        assert membership != other
        assert membership != "not a membership"
