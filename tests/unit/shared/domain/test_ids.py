from uuid import UUID, uuid4

import pytest

from lumen.shared.domain.ids import (
    StudentId,
    TutorId,
    TutorStudentId,
    UserId,
    WorkspaceId,
    WorkspaceMembershipId,
)

UUID_IDS = [UserId, WorkspaceId, TutorStudentId, WorkspaceMembershipId]
ROLE_IDS = [TutorId, StudentId]


class TestGenerate:
    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_generate_returns_own_type(self, id_type):
        generated = id_type.generate()

        assert isinstance(generated, id_type)
        assert isinstance(generated.value, UUID)

    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_generate_is_unique(self, id_type):
        assert id_type.generate() != id_type.generate()


class TestEquality:
    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_same_uuid_is_equal(self, id_type):
        raw = uuid4()

        assert id_type(raw) == id_type(raw)

    def test_different_types_wrapping_the_same_uuid_are_not_equal(self):
        raw = uuid4()

        assert UserId(raw) != WorkspaceId(raw)

    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_is_hashable(self, id_type):
        raw = uuid4()

        assert len({id_type(raw), id_type(raw)}) == 1


class TestImmutability:
    @pytest.mark.parametrize("id_type", UUID_IDS)
    def test_cannot_be_reassigned(self, id_type):
        identifier = id_type.generate()

        with pytest.raises(AttributeError):
            identifier.value = uuid4()


class TestRoleIds:
    @pytest.mark.parametrize("id_type", ROLE_IDS)
    def test_of_wraps_user_id(self, id_type):
        user_id = UserId.generate()

        role_id = id_type.of(user_id)

        assert role_id.value == user_id

    @pytest.mark.parametrize("id_type", ROLE_IDS)
    def test_to_uuid_unwraps_both_levels(self, id_type):
        raw = uuid4()

        assert id_type.of(UserId(raw)).to_uuid() == raw

    def test_tutor_and_student_of_the_same_user_are_not_equal(self):
        user_id = UserId.generate()

        assert TutorId.of(user_id) != StudentId.of(user_id)
