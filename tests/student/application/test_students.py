from decimal import Decimal
from uuid import uuid4

import pytest

from lumen.identity.application.users import UserSummary
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.shared.domain.value_objects import Money
from lumen.shared.errors import InvalidStateError, ResourceNotFoundError
from lumen.shared.pagination import Page, PageRequest
from lumen.student.application.students import (
    ActivateStudentUseCase,
    ArchiveStudentUseCase,
    GetStudentDetailUseCase,
    GetStudentDirectoryUseCase,
    GetStudentSummariesUseCase,
    GetTutorStudentIdsByStudentUseCase,
    UpdateStudentCommand,
    UpdateStudentUseCase,
)
from lumen.student.domain.student import StudentStatus

PRICE = Money(amount=Decimal("120.00"), currency="PLN")
FREE = Money(amount=Decimal("0.00"), currency="PLN")


@pytest.fixture
def page() -> PageRequest:
    return PageRequest(page=0, size=20)


class TestGetStudentDirectory:
    @pytest.fixture
    def use_case(self, tutor_student_repo, user_repo) -> GetStudentDirectoryUseCase:
        return GetStudentDirectoryUseCase(tutor_student_repo, user_repo)

    # GIVEN a roster with one student
    # WHEN the tutor lists the students
    # THEN the entry comes together with the user of the student
    async def test_pairs_each_entry_with_its_student(
        self, use_case, tutor_student_repo, tutor_student, tutor_id, page
    ):
        tutor_student_repo.list_for_tutor.return_value = Page(items=[tutor_student], total=1)

        result = await use_case(tutor_id, None, page)

        assert len(result.items) == 1
        assert result.items[0].entry == tutor_student
        assert result.items[0].student.full_name == "John Doe"

    # GIVEN a tutor with 42 archived students
    # WHEN the tutor asks for a page of them
    # THEN the repository gets exactly this status and page, and its total is returned
    async def test_passes_the_status_and_window_down_and_reports_the_repository_total(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student_repo.list_for_tutor.return_value = Page(items=[tutor_student], total=42)
        page_request = PageRequest(page=2, size=5)

        result = await use_case(tutor_id, StudentStatus.ARCHIVED, page_request)

        tutor_student_repo.list_for_tutor.assert_awaited_once_with(
            tutor_id, StudentStatus.ARCHIVED, page_request
        )
        assert result.total == 42

    # GIVEN a page without entries
    # WHEN the tutor lists the students
    # THEN the total is returned, and no users are looked up
    async def test_skips_the_identity_lookup_when_empty(
        self, use_case, tutor_student_repo, user_repo, tutor_id, page
    ):
        tutor_student_repo.list_for_tutor.return_value = Page(items=[], total=3)

        result = await use_case(tutor_id, None, page)

        assert result == Page(items=[], total=3)
        user_repo.get_by_ids.assert_not_awaited()

    # GIVEN an entry whose user no longer exists
    # WHEN the tutor lists the students
    # THEN the entry is left out, and the total stays as the repository counted it
    async def test_drops_an_entry_whose_user_is_gone(
        self, use_case, tutor_student_repo, user_repo, tutor_student, tutor_id, page
    ):
        tutor_student_repo.list_for_tutor.return_value = Page(items=[tutor_student], total=1)
        user_repo.get_by_ids.return_value = []

        result = await use_case(tutor_id, None, page)

        assert result == Page(items=[], total=1)

    # GIVEN a page with two students
    # WHEN the tutor lists the students
    # THEN both users are looked up in one call
    async def test_looks_the_students_up_in_one_call(
        self,
        use_case,
        tutor_student_repo,
        user_repo,
        tutor_student,
        tutor_id,
        other_student_id,
        page,
    ):
        other = tutor_student.model_copy(update={"student_id": other_student_id})
        tutor_student_repo.list_for_tutor.return_value = Page(items=[tutor_student, other], total=2)

        await use_case(tutor_id, None, page)

        user_repo.get_by_ids.assert_awaited_once_with([tutor_student.student_id, other.student_id])


class TestGetStudentDetail:
    @pytest.fixture
    def use_case(self, tutor_student_repo, user_repo) -> GetStudentDetailUseCase:
        return GetStudentDetailUseCase(tutor_student_repo, user_repo)

    @pytest.fixture
    def tutor_student_repo(self, tutor_student_repo, tutor_student):
        tutor_student_repo.get_for_tutor.return_value = tutor_student
        return tutor_student_repo

    # GIVEN a student in the roster of the tutor
    # WHEN the tutor opens the entry
    # THEN the entry is returned with the user of the student
    async def test_returns_the_entry_with_its_student(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        result = await use_case(tutor_id, tutor_student.id)

        assert (result.entry, result.student.full_name) == (tutor_student, "John Doe")
        tutor_student_repo.get_for_tutor.assert_awaited_once_with(tutor_id, tutor_student.id)

    # GIVEN an entry that the tutor does not have
    # WHEN the tutor opens it
    # THEN the entry is reported as not found, and no user is looked up
    async def test_rejects_an_entry_the_tutor_does_not_have(
        self, use_case, tutor_student_repo, user_repo, tutor_student, tutor_id
    ):
        tutor_student_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "TutorStudent", tutor_student.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, tutor_student.id)

        user_repo.get_by_id.assert_not_awaited()

    # GIVEN an entry whose user no longer exists
    # WHEN the tutor opens it
    # THEN the user is reported as not found
    async def test_rejects_an_entry_whose_user_is_gone(
        self, use_case, user_repo, tutor_student, tutor_id
    ):
        user_repo.get_by_id.return_value = None

        with pytest.raises(ResourceNotFoundError, match="User"):
            await use_case(tutor_id, tutor_student.id)


class TestGetStudentSummaries:
    @pytest.fixture
    def use_case(self, tutor_student_repo, get_users) -> GetStudentSummariesUseCase:
        return GetStudentSummariesUseCase(tutor_student_repo, get_users)

    # GIVEN two entries of the roster, each with a user
    # WHEN their summaries are requested
    # THEN each id leads to its own student, and all users are looked up in one call
    async def test_finds_the_student_of_each_entry_in_one_call(
        self, use_case, tutor_student_repo, get_users, make_tutor_student, make_student
    ):
        john, mary = make_student(), make_student(full_name="Mary Major", email="mary@lumen.io")
        first = make_tutor_student(student_id=john.id)
        second = make_tutor_student(student_id=mary.id)
        tutor_student_repo.get_by_ids.return_value = [second, first]
        get_users.return_value = [UserSummary.of(john), UserSummary.of(mary)]

        students = await use_case([first.id, second.id])

        assert {id: student.full_name for id, student in students.items()} == {
            first.id: "John Doe",
            second.id: "Mary Major",
        }
        tutor_student_repo.get_by_ids.assert_awaited_once_with([first.id, second.id])
        get_users.assert_awaited_once_with([mary.id, john.id])

    # GIVEN an empty list of ids
    # WHEN the summaries are requested
    # THEN the answer is empty, and nothing is looked up
    async def test_skips_the_lookups_when_empty(self, use_case, tutor_student_repo, get_users):
        assert await use_case([]) == {}

        tutor_student_repo.get_by_ids.assert_not_awaited()
        get_users.assert_not_awaited()

    # GIVEN an id without an entry, and an entry whose user no longer exists
    # WHEN their summaries are requested
    # THEN both are left out
    async def test_leaves_out_an_id_without_a_student(
        self, use_case, tutor_student_repo, get_users, tutor_student
    ):
        tutor_student_repo.get_by_ids.return_value = [tutor_student]
        get_users.return_value = []

        assert await use_case([tutor_student.id, TutorStudentId(uuid4())]) == {}


class TestUpdateStudent:
    @pytest.fixture
    def use_case(self, uow, tutor_student_repo) -> UpdateStudentUseCase:
        return UpdateStudentUseCase(uow, tutor_student_repo)

    @pytest.fixture
    def tutor_student_repo(self, tutor_student_repo, tutor_student):
        tutor_student_repo.get_for_tutor.return_value = tutor_student
        return tutor_student_repo

    # GIVEN a student in the roster of the tutor
    # WHEN the tutor sends notes and a price for this student
    # THEN both are written and stored
    async def test_writes_the_notes_and_price(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        command = UpdateStudentCommand(notes="Prefers evenings", custom_lesson_price=PRICE)

        await use_case(tutor_id, tutor_student.id, command)

        assert (tutor_student.notes, tutor_student.custom_lesson_price) == (
            "Prefers evenings",
            PRICE,
        )
        tutor_student_repo.get_for_tutor.assert_awaited_once_with(tutor_id, tutor_student.id)
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    # GIVEN a student with notes and a price of their own
    # WHEN the tutor sends some of the fields, with a value or as null
    # THEN these fields are written or cleared, and the others keep their value
    @pytest.mark.parametrize(
        ("changes", "expected"),
        [
            ({}, ("Prefers evenings", PRICE)),
            ({"notes": "Prefers mornings"}, ("Prefers mornings", PRICE)),
            ({"custom_lesson_price": FREE}, ("Prefers evenings", FREE)),
            ({"notes": None}, (None, PRICE)),
            ({"custom_lesson_price": None}, ("Prefers evenings", None)),
        ],
        ids=["nothing", "notes", "price", "notes-as-null", "price-as-null"],
    )
    async def test_changes_only_the_fields_sent(
        self, use_case, tutor_student, tutor_id, changes, expected
    ):
        tutor_student.update(notes="Prefers evenings", custom_lesson_price=PRICE)

        await use_case(tutor_id, tutor_student.id, UpdateStudentCommand(**changes))

        assert (tutor_student.notes, tutor_student.custom_lesson_price) == expected

    # GIVEN an entry that the tutor does not have
    # WHEN the tutor updates it
    # THEN the entry is reported as not found, and nothing is stored
    async def test_writes_nothing_when_the_tutor_has_no_such_entry(
        self, use_case, tutor_student_repo, uow, tutor_student, tutor_id
    ):
        tutor_student_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "TutorStudent", tutor_student.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, tutor_student.id, UpdateStudentCommand())

        tutor_student_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestArchiveStudent:
    @pytest.fixture
    def use_case(self, uow, tutor_student_repo) -> ArchiveStudentUseCase:
        return ArchiveStudentUseCase(uow, tutor_student_repo)

    @pytest.fixture
    def tutor_student_repo(self, tutor_student_repo, tutor_student):
        tutor_student_repo.get_for_tutor.return_value = tutor_student
        return tutor_student_repo

    # GIVEN an active student of the tutor
    # WHEN the tutor archives the student
    # THEN the entry is archived and stored
    async def test_archives_an_active_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        await use_case(tutor_id, tutor_student.id)

        assert tutor_student.status is StudentStatus.ARCHIVED
        tutor_student_repo.get_for_tutor.assert_awaited_once_with(tutor_id, tutor_student.id)
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    # GIVEN a student who is already archived
    # WHEN the tutor archives the student
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_already_archived_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student.archive()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()

    # GIVEN an entry that the tutor does not have
    # WHEN the tutor archives it
    # THEN the entry is reported as not found, and nothing is stored
    async def test_writes_nothing_when_the_tutor_has_no_such_entry(
        self, use_case, tutor_student_repo, uow, tutor_student, tutor_id
    ):
        tutor_student_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "TutorStudent", tutor_student.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


class TestActivateStudent:
    @pytest.fixture
    def use_case(self, uow, tutor_student_repo) -> ActivateStudentUseCase:
        return ActivateStudentUseCase(uow, tutor_student_repo)

    @pytest.fixture
    def tutor_student_repo(self, tutor_student_repo, tutor_student):
        tutor_student.archive()
        tutor_student_repo.get_for_tutor.return_value = tutor_student
        return tutor_student_repo

    # GIVEN an archived student of the tutor
    # WHEN the tutor activates the student
    # THEN the entry is active and stored
    async def test_activates_an_archived_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        await use_case(tutor_id, tutor_student.id)

        assert tutor_student.status is StudentStatus.ACTIVE
        tutor_student_repo.get_for_tutor.assert_awaited_once_with(tutor_id, tutor_student.id)
        tutor_student_repo.update.assert_awaited_once_with(tutor_student)

    # GIVEN a student who is already active
    # WHEN the tutor activates the student
    # THEN the request is refused, and nothing is stored
    async def test_rejects_an_already_active_entry(
        self, use_case, tutor_student_repo, tutor_student, tutor_id
    ):
        tutor_student.activate()

        with pytest.raises(InvalidStateError):
            await use_case(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()

    # GIVEN an entry that the tutor does not have
    # WHEN the tutor activates it
    # THEN the entry is reported as not found, and nothing is stored
    async def test_writes_nothing_when_the_tutor_has_no_such_entry(
        self, use_case, tutor_student_repo, uow, tutor_student, tutor_id
    ):
        tutor_student_repo.get_for_tutor.side_effect = ResourceNotFoundError(
            "TutorStudent", tutor_student.id
        )

        with pytest.raises(ResourceNotFoundError):
            await use_case(tutor_id, tutor_student.id)

        tutor_student_repo.update.assert_not_awaited()
        uow.commit.assert_not_awaited()


# GIVEN a student with one active roster entry
# WHEN the ids of the roster entries of the student are requested
# THEN only the active entries are asked for, and their ids are returned
async def test_returns_only_the_active_roster_entries(tutor_student_repo):
    student_id = UserId(uuid4())
    entry_id = TutorStudentId(uuid4())
    tutor_student_repo.list_ids_by_student.return_value = [entry_id]

    assert await GetTutorStudentIdsByStudentUseCase(tutor_student_repo)(student_id) == [entry_id]
    tutor_student_repo.list_ids_by_student.assert_awaited_once_with(
        student_id, StudentStatus.ACTIVE
    )
