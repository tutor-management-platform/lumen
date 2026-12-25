from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.workspace import WorkspaceMembership


class TestRemove:
    def test_stamps_the_removal_time(self, membership):
        before = utcnow()

        membership.remove()

        assert membership.removed_at is not None
        assert before <= membership.removed_at <= utcnow()


class TestEquality:
    def test_compares_and_hashes_on_the_id_alone(self, membership, other_roster_entry):
        same_id = membership.model_copy(update={"tutor_student_id": other_roster_entry.id})
        other = WorkspaceMembership(
            workspace_id=membership.workspace_id, tutor_student_id=membership.tutor_student_id
        )

        assert (same_id, hash(same_id)) == (membership, hash(membership))
        assert membership != other
        assert membership != "not a membership"
