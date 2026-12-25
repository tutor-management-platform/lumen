from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import InvalidStateError, ResourceNotFoundError
from lumen.core.schemas.pagination import PageRequest
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.student import TutorStudent
from lumen.workspace.application.workspaces import (
    ActivateWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceCommand,
    CreateWorkspaceUseCase,
    GetAccessibleWorkspaceIdsUseCase,
    GetAccessibleWorkspaceUseCase,
    GetStudentWorkspaceUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    UpdateWorkspaceCommand,
    UpdateWorkspaceUseCase,
    WorkspaceCoMember,
)
from lumen.workspace.domain.workspace import WorkspaceMembership, WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")


class TestCreateWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> CreateWorkspaceUseCase:
        return CreateWorkspaceUseCase(uow, workspace_repo)

    async def test_stores_and_commits_an_active_workspace_with_every_field(
        self, use_case, uow, workspace_repo, tutor_id
    ):
        command = CreateWorkspaceCommand(
            name="Math", description="Evening group", lesson_price=PRICE
        )

        created = await use_case(tutor_id, command)

        assert (
            created.tutor_id,
            created.name,
            created.description,
            created.lesson_price,
            created.status,
        ) == (tutor_id, "Math", "Evening group", PRICE, WorkspaceStatus.ACTIVE)
        workspace_repo.create.assert_awaited_once_with(created)
        uow.commit.assert_awaited_once()


class TestUpdateWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> UpdateWorkspaceUseCase:
        return UpdateWorkspaceUseCase(uow, workspace_repo)

    async def test_writes_and_commits_every_field_given(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        command = UpdateWorkspaceCommand(
            name="Physics", description="Evening group", lesson_price=PRICE
        )

        updated = await use_case(tutor_id, workspace.id, command)

        assert (updated.name, updated.description, updated.lesson_price) == (
            "Physics",
            "Evening group",
            PRICE,
        )
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    async def test_keeps_the_fields_left_out(self, use_case, workspace, tutor_id):
        workspace.update(name="Math", description="Morning group", lesson_price=PRICE)

        updated = await use_case(tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics"))

        assert (updated.name, updated.description, updated.lesson_price) == (
            "Physics",
            "Morning group",
            PRICE,
        )

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics"))

        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetWorkspace:
    @pytest.fixture
    def use_case(self, workspace_repo) -> GetWorkspaceUseCase:
        return GetWorkspaceUseCase(workspace_repo)

    async def test_returns_the_workspace(self, use_case, workspace, tutor_id):
        assert await use_case(tutor_id, workspace.id) == workspace

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)


class TestGetWorkspaces:
    @pytest.fixture
    def get_accessible_workspace_ids(self, workspace) -> AsyncMock:
        return AsyncMock(return_value=[workspace.id])

    @pytest.fixture
    def use_case(self, workspace_repo, get_accessible_workspace_ids) -> GetWorkspacesUseCase:
        return GetWorkspacesUseCase(workspace_repo, get_accessible_workspace_ids)

    @pytest.fixture
    def page(self) -> PageRequest:
        return PageRequest(page=0, size=20)

    async def test_pages_through_the_accessible_workspaces(
        self, use_case, workspace_repo, workspace, tutor_claims, page
    ):
        workspace_repo.list_by_ids.return_value = [workspace]
        workspace_repo.count_by_ids.return_value = 1

        result = await use_case(tutor_claims, None, page)

        assert result.content == [workspace]
        assert result.total_elements == 1
        workspace_repo.list_by_ids.assert_awaited_once_with([workspace.id], None, 20, 0)

    async def test_reports_the_page_geometry(self, use_case, workspace_repo, tutor_claims, page):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 42

        result = await use_case(tutor_claims, None, page)

        assert result.total_elements == 42
        assert result.total_pages == 3

    async def test_passes_the_status_filter(
        self, use_case, workspace_repo, workspace, tutor_claims, page
    ):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 0

        await use_case(tutor_claims, WorkspaceStatus.ARCHIVED, page)

        workspace_repo.count_by_ids.assert_awaited_once_with(
            [workspace.id], WorkspaceStatus.ARCHIVED
        )
        workspace_repo.list_by_ids.assert_awaited_once_with(
            [workspace.id], WorkspaceStatus.ARCHIVED, 20, 0
        )

    async def test_passes_the_page_window(self, use_case, workspace_repo, workspace, tutor_claims):
        workspace_repo.list_by_ids.return_value = []
        workspace_repo.count_by_ids.return_value = 0

        await use_case(tutor_claims, None, PageRequest(page=2, size=5))

        workspace_repo.list_by_ids.assert_awaited_once_with([workspace.id], None, 5, 10)

    async def test_answers_an_empty_page_without_reading_workspaces(
        self, use_case, workspace_repo, get_accessible_workspace_ids, tutor_claims, page
    ):
        get_accessible_workspace_ids.return_value = []

        result = await use_case(tutor_claims, None, page)

        assert result.content == []
        assert result.total_elements == 0
        workspace_repo.count_by_ids.assert_not_awaited()
        workspace_repo.list_by_ids.assert_not_awaited()


class TestArchiveWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> ArchiveWorkspaceUseCase:
        return ArchiveWorkspaceUseCase(uow, workspace_repo)

    async def test_archives_an_active_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ARCHIVED
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_already_archived_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.archive()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestActivateWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> ActivateWorkspaceUseCase:
        return ActivateWorkspaceUseCase(uow, workspace_repo)

    @pytest.fixture
    def workspace_repo(self, workspace_repo, workspace):
        workspace.archive()
        return workspace_repo

    async def test_activates_an_archived_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ACTIVE
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    async def test_rejects_an_already_active_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.activate()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    @pytest.mark.parametrize("owner", ["missing", "foreign"])
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, other_tutor_id, owner
    ):
        if owner == "missing":
            workspace_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError):
            await use_case(other_tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetAccessibleWorkspace:
    @pytest.fixture
    def get_accessible_workspace_ids(self, workspace) -> AsyncMock:
        return AsyncMock(return_value=[workspace.id])

    @pytest.fixture
    def use_case(
        self, workspace_repo, get_accessible_workspace_ids
    ) -> GetAccessibleWorkspaceUseCase:
        return GetAccessibleWorkspaceUseCase(workspace_repo, get_accessible_workspace_ids)

    @pytest.fixture
    def student_claims(self, student_id) -> AccessClaims:
        return AccessClaims(user_id=student_id, role=Role.STUDENT)

    async def test_returns_the_workspace_to_its_tutor(self, use_case, tutor_claims, workspace):
        assert await use_case(tutor_claims, workspace.id) == workspace

    async def test_returns_the_workspace_to_a_member(self, use_case, student_claims, workspace):
        assert await use_case(student_claims, workspace.id) == workspace

    async def test_hides_a_workspace_of_another_tutor(
        self, use_case, workspace_repo, get_accessible_workspace_ids, other_tutor_id, workspace
    ):
        get_accessible_workspace_ids.return_value = []

        with pytest.raises(ResourceNotFoundError):
            await use_case(AccessClaims(user_id=other_tutor_id, role=Role.TUTOR), workspace.id)
        workspace_repo.get_by_id.assert_not_awaited()

    async def test_hides_a_workspace_from_a_non_member(
        self, use_case, get_accessible_workspace_ids, student_claims, workspace
    ):
        get_accessible_workspace_ids.return_value = []

        with pytest.raises(ResourceNotFoundError):
            await use_case(student_claims, workspace.id)

    async def test_answers_an_unknown_id_the_same_way(self, use_case, tutor_claims):
        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_claims, WorkspaceId(uuid4()))


class TestGetAccessibleWorkspaceIds:
    @pytest.fixture
    def get_tutor_student_ids(self) -> AsyncMock:
        return AsyncMock(return_value=[])

    @pytest.fixture
    def use_case(self, workspace_repo, get_tutor_student_ids) -> GetAccessibleWorkspaceIdsUseCase:
        return GetAccessibleWorkspaceIdsUseCase(workspace_repo, get_tutor_student_ids)

    @pytest.fixture
    def student_claims(self, student_id) -> AccessClaims:
        return AccessClaims(user_id=student_id, role=Role.STUDENT)

    async def test_gives_a_tutor_their_own_workspaces(
        self, use_case, workspace_repo, get_tutor_student_ids, tutor_claims, workspace, tutor_id
    ):
        workspace_repo.get_workspace_ids_by_tutor.return_value = [workspace.id]

        assert await use_case(tutor_claims) == [workspace.id]
        workspace_repo.get_workspace_ids_by_tutor.assert_awaited_once_with(tutor_id)
        get_tutor_student_ids.assert_not_awaited()

    async def test_gives_a_member_student_the_workspaces_of_their_roster_entries(
        self, use_case, workspace_repo, get_tutor_student_ids, student_claims, workspace, student_id
    ):
        entry_id = TutorStudentId(uuid4())
        get_tutor_student_ids.return_value = [entry_id]
        workspace_repo.get_workspace_ids_by_members.return_value = [workspace.id]

        assert await use_case(student_claims) == [workspace.id]
        get_tutor_student_ids.assert_awaited_once_with(student_id)
        workspace_repo.get_workspace_ids_by_members.assert_awaited_once_with([entry_id])
        workspace_repo.get_workspace_ids_by_tutor.assert_not_awaited()

    async def test_gives_a_student_outside_every_workspace_nothing(
        self, use_case, workspace_repo, get_tutor_student_ids, student_claims
    ):
        get_tutor_student_ids.return_value = [TutorStudentId(uuid4())]
        workspace_repo.get_workspace_ids_by_members.return_value = []

        assert await use_case(student_claims) == []

    async def test_gives_a_student_without_active_roster_entries_nothing(
        self, use_case, workspace_repo, get_tutor_student_ids, student_claims
    ):
        workspace_repo.get_workspace_ids_by_members.return_value = []

        assert await use_case(student_claims) == []
        workspace_repo.get_workspace_ids_by_members.assert_awaited_once_with([])


class TestGetStudentWorkspace:
    @pytest.fixture
    def get_accessible_workspace(self, workspace) -> AsyncMock:
        return AsyncMock(return_value=workspace)

    @pytest.fixture
    def tutor_user(self, make_student, tutor_id):
        return make_student(
            id=tutor_id, full_name="Ada Lovelace", email="ada@lumen.io", role=Role.TUTOR
        )

    @pytest.fixture
    def claims(self, student_id) -> AccessClaims:
        return AccessClaims(user_id=student_id, role=Role.STUDENT)

    @pytest.fixture
    def use_case(
        self, get_accessible_workspace, membership_repo, tutor_student_repo, user_repo
    ) -> GetStudentWorkspaceUseCase:
        return GetStudentWorkspaceUseCase(
            get_accessible_workspace, membership_repo, tutor_student_repo, user_repo
        )

    @pytest.fixture
    def member_of_workspace(self, membership_repo, user_repo, membership, tutor_user, student_user):
        membership_repo.list_active.return_value = [membership]
        user_repo.get_by_ids.return_value = [tutor_user, student_user]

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
