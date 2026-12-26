from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from lumen.shared.domain.mixins import utcnow
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidStateError
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership, WorkspaceStatus

PAST = datetime(2020, 1, 1, tzinfo=UTC)

PRICE = Money(amount=Decimal("150.00"), currency="PLN")

UNUSABLE_NAMES = pytest.mark.parametrize(
    "name", ["", "   ", "x" * 256], ids=["empty", "blank", "too-long"]
)


class TestCreate:
    # GIVEN a tutor and a name
    # WHEN a class is created
    # THEN it is active
    def test_starts_active(self, workspace):
        assert workspace.status is WorkspaceStatus.ACTIVE
        assert workspace.is_active

    # GIVEN a name with spaces around it
    # WHEN a class is created with it
    # THEN the spaces are removed
    def test_strips_the_name(self, make_workspace):
        assert make_workspace(name="  Math  ").name == "Math"

    # GIVEN a name that is empty, blank or too long
    # WHEN a class is created with it
    # THEN the name is refused
    @UNUSABLE_NAMES
    def test_rejects_an_unusable_name(self, tutor_id, name):
        with pytest.raises(ValueError, match="name"):
            Workspace(tutor_id=tutor_id, name=name)


class TestUpdate:
    # GIVEN a class
    # WHEN all its fields are updated
    # THEN it has the new values, and the spaces around the name are removed
    def test_writes_every_field_and_strips_the_name(self, workspace):
        workspace.update(name="  Physics  ", description="Evening group", lesson_price=PRICE)

        assert (workspace.name, workspace.description, workspace.lesson_price) == (
            "Physics",
            "Evening group",
            PRICE,
        )

    # GIVEN a name that is empty, blank or too long
    # WHEN a class is updated with it
    # THEN the name is refused
    @UNUSABLE_NAMES
    def test_rejects_an_unusable_name(self, workspace, name):
        with pytest.raises(ValueError, match="name"):
            workspace.update(name=name, description=None, lesson_price=None)


class TestArchive:
    # GIVEN an active class
    # WHEN it is archived
    # THEN its status is "archived", and it is not active
    def test_moves_an_active_workspace_to_archived(self, workspace):
        workspace.archive()

        assert workspace.status is WorkspaceStatus.ARCHIVED
        assert not workspace.is_active

    # GIVEN an archived class
    # WHEN it is archived again
    # THEN the change is refused
    def test_rejects_an_already_archived_workspace(self, workspace):
        workspace.archive()

        with pytest.raises(InvalidStateError, match="already archived"):
            workspace.archive()


class TestActivate:
    # GIVEN an archived class
    # WHEN it is activated
    # THEN its status is "active"
    def test_moves_an_archived_workspace_back(self, workspace):
        workspace.archive()

        workspace.activate()

        assert workspace.status is WorkspaceStatus.ACTIVE

    # GIVEN an active class
    # WHEN it is activated
    # THEN the change is refused
    def test_rejects_an_already_active_workspace(self, workspace):
        with pytest.raises(InvalidStateError, match="already active"):
            workspace.activate()


# GIVEN a class that was changed long ago
# WHEN it is updated, archived or activated
# THEN it has a new time of the last change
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
    # GIVEN two classes with one id and different names, and one more class
    # WHEN they are compared
    # THEN the first two are equal and have the same hash, and the other one is different
    def test_compares_and_hashes_on_the_id_alone(self, workspace, make_workspace):
        same_id = workspace.model_copy(update={"name": "Physics"})

        assert (same_id, hash(same_id)) == (workspace, hash(workspace))
        assert workspace != make_workspace()
        assert workspace != "not a workspace"


class TestCovers:
    # GIVEN a student who joined or left the class around some moment
    # WHEN the membership is asked about this moment
    # THEN it covers the moment from the joining on and until the removal, without its last moment
    @pytest.mark.parametrize(
        ("period", "covered"),
        [
            ({}, True),
            ({"added_at": PAST + timedelta(hours=1)}, False),
            ({"added_at": PAST}, True),
            ({"removed_at": PAST - timedelta(days=1)}, False),
            ({"removed_at": PAST}, False),
            ({"removed_at": PAST + timedelta(hours=2)}, True),
        ],
        ids=["active", "added-after", "added-at", "removed-before", "removed-at", "removed-after"],
    )
    def test_covers_a_moment_between_joining_and_removal(self, membership, period, covered):
        joined = {"added_at": PAST - timedelta(days=30)}

        assert membership.model_copy(update=joined | period).covers(PAST) is covered


class TestRemove:
    # GIVEN an active membership
    # WHEN it is removed
    # THEN it has the time of the removal
    def test_stamps_the_removal_time(self, membership):
        before = utcnow()

        membership.remove()

        assert membership.removed_at is not None
        assert before <= membership.removed_at <= utcnow()


class TestMembershipEquality:
    # GIVEN two memberships with one id and different students, and one more membership
    # WHEN they are compared
    # THEN the first two are equal and have the same hash, and the other one is different
    def test_compares_and_hashes_on_the_id_alone(self, membership, other_roster_entry):
        same_id = membership.model_copy(update={"tutor_student_id": other_roster_entry.id})
        other = WorkspaceMembership(
            workspace_id=membership.workspace_id, tutor_student_id=membership.tutor_student_id
        )

        assert (same_id, hash(same_id)) == (membership, hash(membership))
        assert membership != other
        assert membership != "not a membership"
