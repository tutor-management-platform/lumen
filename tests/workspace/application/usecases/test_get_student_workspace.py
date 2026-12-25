from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import UserId
from lumen.student.domain.entities import TutorStudent
from lumen.workspace.application.dto import WorkspaceCoMember
from lumen.workspace.application.usecases import GetStudentWorkspaceUseCase
from lumen.workspace.domain.entities import WorkspaceMembership
from lumen.workspace.domain.enums import WorkspaceStatus


@pytest.fixture
def get_accessible_workspace(workspace) -> AsyncMock:
    return AsyncMock(return_value=workspace)


@pytest.fixture
def tutor_user(make_student, tutor_id):
    return make_student(
        id=tutor_id, full_name="Ada Lovelace", email="ada@lumen.io", role=Role.TUTOR
    )


@pytest.fixture
def claims(student_id) -> AccessClaims:
    return AccessClaims(user_id=student_id, role=Role.STUDENT)


@pytest.fixture
def use_case(
    get_accessible_workspace, membership_repo, tutor_student_repo, user_repo
) -> GetStudentWorkspaceUseCase:
    return GetStudentWorkspaceUseCase(
        get_accessible_workspace, membership_repo, tutor_student_repo, user_repo
    )


@pytest.fixture
def member_of_workspace(membership_repo, user_repo, membership, tutor_user, student_user):
    membership_repo.list_active.return_value = [membership]
    user_repo.get_by_ids.return_value = [tutor_user, student_user]


class TestGetStudentWorkspace:
    @pytest.mark.usefixtures("member_of_workspace")
    async def test_shows_a_member_the_tutor_and_the_members(
        self, use_case, user_repo, claims, workspace, tutor_id, student_id
    ):
        view = await use_case(claims, workspace.id)

        assert view.workspace == workspace
        assert view.tutor.id == tutor_id
        assert view.tutor.full_name == "Ada Lovelace"
        assert view.members == [WorkspaceCoMember(full_name="John Doe", email="john@lumen.io")]
        user_repo.get_by_ids.assert_awaited_once_with([tutor_id, student_id])

    async def test_lists_the_other_members_of_a_group(
        self,
        use_case,
        membership_repo,
        tutor_student_repo,
        user_repo,
        make_student,
        membership,
        roster_entry,
        tutor_user,
        student_user,
        claims,
        workspace,
        tutor_id,
    ):
        classmate = make_student(full_name="Mary Major", email="mary@lumen.io")
        classmate_entry = TutorStudent(tutor_id=tutor_id, student_id=UserId(classmate.id))
        membership_repo.list_active.return_value = [
            membership,
            WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=classmate_entry.id),
        ]
        tutor_student_repo.get_by_ids.return_value = [roster_entry, classmate_entry]
        user_repo.get_by_ids.return_value = [tutor_user, student_user, classmate]

        view = await use_case(claims, workspace.id)

        assert [member.full_name for member in view.members] == ["John Doe", "Mary Major"]

    async def test_leaves_out_a_member_removed_from_the_workspace(
        self,
        use_case,
        membership_repo,
        tutor_student_repo,
        user_repo,
        tutor_user,
        claims,
        workspace,
    ):
        membership_repo.list_active.return_value = []
        tutor_student_repo.get_by_ids.return_value = []
        user_repo.get_by_ids.return_value = [tutor_user]

        assert (await use_case(claims, workspace.id)).members == []

    @pytest.mark.usefixtures("member_of_workspace")
    async def test_still_opens_an_archived_workspace(self, use_case, claims, workspace):
        workspace.archive()

        assert (await use_case(claims, workspace.id)).workspace.status is WorkspaceStatus.ARCHIVED

    async def test_hides_the_workspace_from_a_non_member(
        self, use_case, get_accessible_workspace, membership_repo, user_repo, claims
    ):
        workspace_id = uuid4()
        get_accessible_workspace.side_effect = ResourceNotFoundError("Workspace", workspace_id)

        with pytest.raises(ResourceNotFoundError):
            await use_case(claims, workspace_id)
        membership_repo.list_active.assert_not_awaited()
        user_repo.get_by_ids.assert_not_awaited()
