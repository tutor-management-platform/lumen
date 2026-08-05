from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities import WorkspaceMembership


class TestCreate:
    def test_records_the_pairing(self, membership, workspace, student_id):
        assert membership.workspace_id == workspace.id
        assert membership.student_id == student_id

    def test_stamps_the_join_time(self, membership):
        assert membership.joined_at <= utcnow()

    def test_generates_an_id(self, workspace, student_id):
        first = WorkspaceMembership(workspace_id=workspace.id, student_id=student_id)
        second = WorkspaceMembership(workspace_id=workspace.id, student_id=student_id)

        assert first.id != second.id


class TestEquality:
    def test_compares_on_the_id_alone(self, membership, other_student_id):
        same_id = membership.model_copy(update={"student_id": other_student_id})

        assert same_id == membership
        assert hash(same_id) == hash(membership)

    def test_differs_from_another_membership(self, membership, workspace, student_id):
        other = WorkspaceMembership(workspace_id=workspace.id, student_id=student_id)

        assert membership != other

    def test_does_not_compare_to_other_types(self, membership):
        assert membership != "not a membership"
