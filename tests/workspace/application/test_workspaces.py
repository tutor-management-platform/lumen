from decimal import Decimal
from unittest.mock import Mock, call
from uuid import uuid4

import pytest

from lumen.core.storage.outbox import DeleteStoredFolder
from lumen.identity.domain.user import Role
from lumen.shared.domain.ids import HomeworkId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidStateError, ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.domain.student import TutorStudent
from lumen.workspace.application.workspaces import (
    ActivateWorkspaceUseCase,
    ArchiveWorkspaceUseCase,
    CreateWorkspaceCommand,
    CreateWorkspaceUseCase,
    GetAccessibleWorkspaceUseCase,
    GetStudentWorkspaceUseCase,
    GetWorkspacesUseCase,
    GetWorkspaceUseCase,
    HomeworkCount,
    UpdateWorkspaceCommand,
    UpdateWorkspaceUseCase,
    WorkspaceCoMember,
    WorkspaceService,
)
from lumen.workspace.domain.workspace import WorkspaceMembership, WorkspaceStatus

PRICE = Money(amount=Decimal("150.00"), currency="PLN")
PAGE = PageRequest(page=2, size=5)


class TestWorkspaceService:
    @pytest.fixture
    def service(self, workspace_repo, homework_repo, submission_repo, outbox) -> WorkspaceService:
        return WorkspaceService(workspace_repo, homework_repo, submission_repo, outbox)

    # GIVEN a class with homework and submissions
    # WHEN they are counted
    # THEN both numbers are returned
    async def test_counts_the_homework_and_the_submissions(
        self, service, homework_repo, submission_repo, workspace, tutor_id
    ):
        homework_repo.count.return_value = 4
        submission_repo.count_submitted.return_value = 7

        counted = await service.count_homework(tutor_id, workspace.id)

        assert counted == HomeworkCount(homeworks=4, submissions=7)
        homework_repo.count.assert_awaited_once_with(workspace.id)
        submission_repo.count_submitted.assert_awaited_once_with(workspace.id)

    # GIVEN a class with two homeworks
    # WHEN the class is deleted
    # THEN the homework goes first, and the folder of each is queued for deletion
    async def test_deletes_the_workspace_with_the_folders_of_its_homework(
        self, service, workspace_repo, homework_repo, outbox, workspace, tutor_id
    ):
        homework_ids = [HomeworkId(uuid4()), HomeworkId(uuid4())]
        homework_repo.delete_all.return_value = homework_ids
        steps = Mock()
        steps.attach_mock(homework_repo.delete_all, "delete_homework")
        steps.attach_mock(workspace_repo.delete, "delete_workspace")

        await service.delete(tutor_id, workspace.id)

        assert steps.mock_calls == [
            call.delete_homework(workspace.id),
            call.delete_workspace(workspace.id),
        ]
        assert [item.args[1] for item in outbox.enqueue.await_args_list] == [
            DeleteStoredFolder(prefix=f"homeworks/{homework_id}") for homework_id in homework_ids
        ]

    # GIVEN a class that is missing or belongs to another tutor
    # WHEN its homework is counted and it is deleted
    # THEN both raise a "not found" error, and nothing is deleted
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, service, workspace_repo, homework_repo, foreign_workspace, workspace, tutor_id
    ):
        for step in (service.count_homework, service.delete):
            with pytest.raises(ResourceNotFoundError):
                await step(tutor_id, workspace.id)

        homework_repo.delete_all.assert_not_awaited()
        workspace_repo.delete.assert_not_awaited()


class TestCreateWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> CreateWorkspaceUseCase:
        return CreateWorkspaceUseCase(uow, workspace_repo)

    # GIVEN a name, a description and a price
    # WHEN the tutor creates a class with them
    # THEN the class is active, has these values and is stored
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

    # GIVEN a class of the tutor
    # WHEN the tutor sends a new value for every field
    # THEN the class has the new values and is stored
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

    # GIVEN a workspace with a description and a price
    # WHEN the tutor sends some of the fields, with a value or as null
    # THEN these fields are written or cleared, and the others keep their value
    @pytest.mark.parametrize(
        ("changes", "expected"),
        [
            ({}, ("Math", "Morning group", PRICE)),
            ({"name": "Physics"}, ("Physics", "Morning group", PRICE)),
            ({"description": None}, ("Math", None, PRICE)),
            ({"lesson_price": None}, ("Math", "Morning group", None)),
        ],
        ids=["nothing", "name", "description-as-null", "price-as-null"],
    )
    async def test_changes_only_the_fields_sent(
        self, use_case, workspace, tutor_id, changes, expected
    ):
        workspace.update(name="Math", description="Morning group", lesson_price=PRICE)

        updated = await use_case(tutor_id, workspace.id, UpdateWorkspaceCommand(**changes))

        assert (updated.name, updated.description, updated.lesson_price) == expected

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN it is updated
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id, UpdateWorkspaceCommand(name="Physics"))

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetWorkspace:
    @pytest.fixture
    def use_case(self, workspace_repo) -> GetWorkspaceUseCase:
        return GetWorkspaceUseCase(workspace_repo)

    # GIVEN a class of the tutor
    # WHEN the tutor opens it
    # THEN the class is returned
    async def test_returns_the_workspace(self, use_case, workspace, tutor_id):
        assert await use_case(tutor_id, workspace.id) == workspace

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN it is opened
    # THEN the class is not found
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)


class TestGetAccessibleWorkspace:
    @pytest.fixture
    def use_case(self, workspace_repo, get_tutor_student_ids) -> GetAccessibleWorkspaceUseCase:
        return GetAccessibleWorkspaceUseCase(workspace_repo, get_tutor_student_ids)

    # GIVEN a class of the tutor
    # WHEN the tutor opens it
    # THEN the class is loaded by its tutor
    async def test_returns_the_workspace_of_its_tutor(
        self, use_case, workspace_repo, workspace, tutor_claims, tutor_id
    ):
        assert await use_case(tutor_claims, workspace.id) == workspace

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        workspace_repo.get_for_student.assert_not_awaited()

    # GIVEN a student who is in an active class
    # WHEN the student opens it
    # THEN the class is loaded through the roster entries of the student
    async def test_returns_an_active_workspace_to_a_member(
        self, use_case, workspace_repo, workspace, student_claims, roster_entry
    ):
        assert await use_case(student_claims, workspace.id) == workspace

        workspace_repo.get_for_student.assert_awaited_once_with([roster_entry.id], workspace.id)
        workspace_repo.get_for_tutor.assert_not_awaited()

    # GIVEN a student who is not in the class or was removed from it
    # WHEN the student opens it
    # THEN the class is not found
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_from_a_student_outside_it(
        self, use_case, workspace, student_claims
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(student_claims, workspace.id)

    # GIVEN a student who is in an archived class
    # WHEN the student opens it
    # THEN the class is returned
    async def test_keeps_an_archived_workspace_for_a_member(
        self, use_case, workspace_repo, make_workspace, student_claims
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_student.return_value = archived

        assert await use_case(student_claims, archived.id) == archived

    # GIVEN an archived class of the tutor
    # WHEN the tutor opens it
    # THEN the class is returned
    async def test_keeps_an_archived_workspace_for_its_tutor(
        self, use_case, workspace_repo, make_workspace, tutor_claims
    ):
        archived = make_workspace(status=WorkspaceStatus.ARCHIVED)
        workspace_repo.get_for_tutor.return_value = archived

        assert await use_case(tutor_claims, archived.id) == archived


class TestGetWorkspaces:
    @pytest.fixture
    def use_case(self, workspace_repo, get_tutor_student_ids) -> GetWorkspacesUseCase:
        return GetWorkspacesUseCase(workspace_repo, get_tutor_student_ids)

    # GIVEN a tutor with classes
    # WHEN the tutor lists them with a status and a page
    # THEN the classes of this tutor are returned for this status and page
    async def test_gives_a_tutor_a_page_of_their_own_workspaces(
        self, use_case, workspace_repo, get_tutor_student_ids, workspace, tutor_claims, tutor_id
    ):
        page = Page(items=[workspace], total=11)
        workspace_repo.list_for_tutor.return_value = page

        assert await use_case(tutor_claims, WorkspaceStatus.ARCHIVED, PAGE) == page
        workspace_repo.list_for_tutor.assert_awaited_once_with(
            tutor_id, WorkspaceStatus.ARCHIVED, PAGE
        )
        workspace_repo.list_for_student.assert_not_awaited()
        get_tutor_student_ids.assert_not_awaited()

    # GIVEN a student who attends classes
    # WHEN the student lists them with a status and a page
    # THEN the classes that the student attends are returned for this status and page
    async def test_gives_a_student_a_page_of_the_workspaces_they_attend(
        self,
        use_case,
        workspace_repo,
        get_tutor_student_ids,
        workspace,
        roster_entry,
        student_claims,
        student_id,
    ):
        page = Page(items=[workspace], total=11)
        workspace_repo.list_for_student.return_value = page

        assert await use_case(student_claims, WorkspaceStatus.ARCHIVED, PAGE) == page
        get_tutor_student_ids.assert_awaited_once_with(student_id)
        workspace_repo.list_for_student.assert_awaited_once_with(
            [roster_entry.id], WorkspaceStatus.ARCHIVED, PAGE
        )
        workspace_repo.list_for_tutor.assert_not_awaited()


class TestArchiveWorkspace:
    @pytest.fixture
    def use_case(self, uow, workspace_repo) -> ArchiveWorkspaceUseCase:
        return ArchiveWorkspaceUseCase(uow, workspace_repo)

    # GIVEN an active class
    # WHEN the tutor archives it
    # THEN the class is archived and stored
    async def test_archives_an_active_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ARCHIVED
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    # GIVEN an archived class
    # WHEN the tutor archives it again
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_already_archived_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.archive()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN it is archived
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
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

    # GIVEN an archived class
    # WHEN the tutor activates it
    # THEN the class is active and stored
    async def test_activates_an_archived_workspace(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        await use_case(tutor_id, workspace.id)

        assert workspace.status is WorkspaceStatus.ACTIVE
        workspace_repo.update.assert_awaited_once_with(workspace)
        uow.commit.assert_awaited_once()

    # GIVEN an active class
    # WHEN the tutor activates it
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_already_active_workspace(
        self, use_case, workspace_repo, workspace, tutor_id
    ):
        workspace.activate()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, workspace.id)

        workspace_repo.update.assert_not_awaited()

    # GIVEN a class that does not exist or belongs to another tutor
    # WHEN it is activated
    # THEN the class is not found, and nothing is stored
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_a_workspace_that_is_missing_or_foreign(
        self, use_case, uow, workspace_repo, workspace, tutor_id
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(tutor_id, workspace.id)

        workspace_repo.get_for_tutor.assert_awaited_once_with(tutor_id, workspace.id)
        workspace_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestGetStudentWorkspace:
    @pytest.fixture
    def tutor_user(self, make_student, tutor_id):
        return make_student(
            id=tutor_id, full_name="Ada Lovelace", email="ada@lumen.io", role=Role.TUTOR
        )

    @pytest.fixture
    def use_case(
        self, workspace_repo, membership_repo, tutor_student_repo, user_repo, get_tutor_student_ids
    ) -> GetStudentWorkspaceUseCase:
        return GetStudentWorkspaceUseCase(
            workspace_repo, membership_repo, tutor_student_repo, user_repo, get_tutor_student_ids
        )

    @pytest.fixture
    def member_of_workspace(self, membership_repo, user_repo, membership, tutor_user, student_user):
        membership_repo.list_active.return_value = [membership]
        user_repo.get_by_ids.return_value = [tutor_user, student_user]

    # GIVEN a student who attends a class
    # WHEN the student opens it
    # THEN the class is returned with its tutor and its members
    @pytest.mark.usefixtures("member_of_workspace")
    async def test_shows_a_member_the_tutor_and_the_members(
        self, use_case, user_repo, workspace, tutor_id, student_id
    ):
        view = await use_case(student_id, workspace.id)

        assert view.workspace == workspace
        assert view.tutor.id == tutor_id
        assert view.tutor.full_name == "Ada Lovelace"
        assert view.members == [WorkspaceCoMember(full_name="John Doe", email="john@lumen.io")]
        user_repo.get_by_ids.assert_awaited_once_with([tutor_id, student_id])

    # GIVEN a class with two students
    # WHEN one of them opens it
    # THEN both students are listed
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
        workspace,
        tutor_id,
        student_id,
    ):
        classmate = make_student(full_name="Mary Major", email="mary@lumen.io")
        classmate_entry = TutorStudent(tutor_id=tutor_id, student_id=UserId(classmate.id))
        membership_repo.list_active.return_value = [
            membership,
            WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=classmate_entry.id),
        ]
        tutor_student_repo.get_by_ids.return_value = [roster_entry, classmate_entry]
        user_repo.get_by_ids.return_value = [tutor_user, student_user, classmate]

        view = await use_case(student_id, workspace.id)

        assert [member.full_name for member in view.members] == ["John Doe", "Mary Major"]

    # GIVEN a class that no longer has active members
    # WHEN a student opens it
    # THEN the list of members is empty
    async def test_leaves_out_a_member_removed_from_the_workspace(
        self,
        use_case,
        membership_repo,
        tutor_student_repo,
        user_repo,
        tutor_user,
        workspace,
        student_id,
    ):
        membership_repo.list_active.return_value = []
        tutor_student_repo.get_by_ids.return_value = []
        user_repo.get_by_ids.return_value = [tutor_user]

        assert (await use_case(student_id, workspace.id)).members == []

    # GIVEN an archived class that the student attends
    # WHEN the student opens it
    # THEN the class is returned as archived
    @pytest.mark.usefixtures("member_of_workspace")
    async def test_still_opens_an_archived_workspace(self, use_case, workspace, student_id):
        workspace.archive()

        assert (
            await use_case(student_id, workspace.id)
        ).workspace.status is WorkspaceStatus.ARCHIVED

    # GIVEN a class that the student does not attend
    # WHEN the student opens it
    # THEN the class is not found, and neither members nor users are read
    @pytest.mark.usefixtures("foreign_workspace")
    async def test_hides_the_workspace_from_a_non_member(
        self,
        use_case,
        workspace_repo,
        membership_repo,
        user_repo,
        get_tutor_student_ids,
        roster_entry,
        workspace,
        student_id,
    ):
        with pytest.raises(ResourceNotFoundError, match="Workspace"):
            await use_case(student_id, workspace.id)

        get_tutor_student_ids.assert_awaited_once_with(student_id)
        workspace_repo.get_for_student.assert_awaited_once_with([roster_entry.id], workspace.id)
        membership_repo.list_active.assert_not_awaited()
        user_repo.get_by_ids.assert_not_awaited()
