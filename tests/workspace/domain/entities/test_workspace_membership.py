from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities import WorkspaceMembership


class TestCreate:
    def test_records_the_pairing(self, membership, workspace, roster_entry):
        assert membership.workspace_id == workspace.id
        assert membership.tutor_student_id == roster_entry.id

    def test_stamps_the_join_time(self, membership):
        assert membership.added_at <= utcnow()

    def test_starts_active(self, membership):
        assert membership.removed_at is None

    def test_generates_an_id(self, workspace, roster_entry):
        first = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)
        second = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)

        assert first.id != second.id


class TestRemove:
    def test_stamps_the_removal_time(self, membership):
        before = utcnow()

        membership.remove()

        assert membership.removed_at is not None
        assert before <= membership.removed_at <= utcnow()


class TestEquality:
    def test_compares_on_the_id_alone(self, membership, other_roster_entry):
        same_id = membership.model_copy(update={"tutor_student_id": other_roster_entry.id})

        assert same_id == membership
        assert hash(same_id) == hash(membership)

    def test_differs_from_another_membership(self, membership, workspace, roster_entry):
        other = WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=roster_entry.id)

        assert membership != other

    def test_does_not_compare_to_other_types(self, membership):
        assert membership != "not a membership"
