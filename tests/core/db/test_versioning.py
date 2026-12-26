from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, NamedTuple

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from lumen.core.errors import DataChangedError
from lumen.identity.domain.user import Role, TutorProfile, User
from lumen.identity.infrastructure.models import UserModel
from lumen.identity.infrastructure.repositories import (
    SqlAlchemyTutorProfileRepository,
    SqlAlchemyUserRepository,
)
from lumen.material.domain.category import MaterialCategory
from lumen.material.domain.material import Material
from lumen.material.infrastructure.repositories import (
    SqlAlchemyMaterialCategoryRepository,
    SqlAlchemyMaterialRepository,
)
from lumen.scheduling.domain.lesson import Lesson
from lumen.scheduling.infrastructure.repositories.lesson import SqlAlchemyLessonRepository
from lumen.shared.domain.value_objects import Money
from lumen.student.domain.invitation import InvitationStatus, StudentInvitation
from lumen.student.domain.student import TutorStudent
from lumen.student.infrastructure.repositories import (
    SqlAlchemyStudentInvitationRepository,
    SqlAlchemyTutorStudentRepository,
)
from lumen.workspace.domain.homework import Homework
from lumen.workspace.domain.workspace import Workspace, WorkspaceMembership
from lumen.workspace.infrastructure.repositories.homework import SQLAlchemyHomeworkRepository
from lumen.workspace.infrastructure.repositories.workspace import (
    SqlAlchemyWorkspaceMembershipRepository,
    SqlAlchemyWorkspaceRepository,
)

MONDAY = datetime(2026, 9, 7, 17, 0, tzinfo=UTC)
TUESDAY = datetime(2026, 9, 8, 17, 0, tzinfo=UTC)

type Stored = dict[type, Any]


class Case(NamedTuple):
    repository: Callable[[AsyncSession], Any]
    load: Callable[[Any, Stored], Awaitable[Any]]
    field: str
    theirs: object
    mine: object


async def load_membership(memberships, stored: Stored) -> WorkspaceMembership:
    [membership] = await memberships.list_for_tutor(stored[User].id)
    return membership


CASES = {
    "user": Case(
        SqlAlchemyUserRepository,
        lambda users, stored: users.get_by_id(stored[User].id),
        "full_name",
        "Ada King",
        "Ada Byron",
    ),
    "tutor_profile": Case(
        SqlAlchemyTutorProfileRepository,
        lambda profiles, stored: profiles.get_by_user_id(stored[User].id),
        "default_lesson_price",
        Money(amount=Decimal("100.00"), currency="PLN"),
        Money(amount=Decimal("200.00"), currency="EUR"),
    ),
    "tutor_student": Case(
        SqlAlchemyTutorStudentRepository,
        lambda roster, stored: roster.get_for_tutor(stored[User].id, stored[TutorStudent].id),
        "notes",
        "Prefers evenings",
        "Prefers mornings",
    ),
    "student_invitation": Case(
        SqlAlchemyStudentInvitationRepository,
        lambda invitations, stored: invitations.get_by_id(stored[StudentInvitation].id),
        "status",
        InvitationStatus.REVOKED,
        InvitationStatus.ACCEPTED,
    ),
    "workspace": Case(
        SqlAlchemyWorkspaceRepository,
        lambda workspaces, stored: workspaces.get_for_tutor(stored[User].id, stored[Workspace].id),
        "name",
        "Physics",
        "Chemistry",
    ),
    "workspace_student": Case(
        SqlAlchemyWorkspaceMembershipRepository, load_membership, "removed_at", MONDAY, TUESDAY
    ),
    "homework": Case(
        SQLAlchemyHomeworkRepository,
        lambda homeworks, stored: homeworks.get_for_tutor(stored[User].id, stored[Homework].id),
        "title",
        "Second essay",
        "Third essay",
    ),
    "lesson": Case(
        SqlAlchemyLessonRepository,
        lambda lessons, stored: lessons.get_by_id(stored[Lesson].id),
        "scheduled_start",
        MONDAY,
        TUESDAY,
    ),
    "material": Case(
        SqlAlchemyMaterialRepository,
        lambda materials, stored: materials.get_for_tutor(stored[User].id, stored[Material].id),
        "title",
        "Past simple",
        "Past perfect",
    ),
    "material_category": Case(
        SqlAlchemyMaterialCategoryRepository,
        lambda categories, stored: categories.get_for_tutor(
            stored[User].id, stored[MaterialCategory].id
        ),
        "name",
        "Vocabulary",
        "Listening",
    ),
}

every_repository = pytest.mark.parametrize("case", CASES.values(), ids=CASES)


@pytest.fixture
async def stored(session) -> Stored:
    student = User(email="student@lumen.io", password_hash=None, full_name="Eve", role=Role.STUDENT)
    tutor = User(email="tutor@lumen.io", password_hash=None, full_name="Ada", role=Role.TUTOR)
    entry = TutorStudent(tutor_id=tutor.id, student_id=student.id)
    invitation = StudentInvitation.issue(tutor.id, "anna@lumen.io")
    workspace = Workspace(tutor_id=tutor.id, name="Math")
    homework = Homework(workspace_id=workspace.id, title="Essay", description="One page")
    lesson = Lesson(
        tutor_id=tutor.id,
        scheduled_start=datetime(2026, 9, 1, 17, 0, tzinfo=UTC),
        duration_minutes=60,
    )
    material = Material(
        tutor_id=tutor.id,
        title="Present perfect",
        file_name="tenses.pdf",
        mime_type="application/pdf",
        file_size_bytes=1024,
        s3_object_key="materials/tenses.pdf",
    )
    category = MaterialCategory(tutor_id=tutor.id, name="Grammar")

    await SqlAlchemyUserRepository(session).create(student)
    await SqlAlchemyUserRepository(session).create(tutor)
    await SqlAlchemyTutorProfileRepository(session).create(TutorProfile(user_id=tutor.id))
    await SqlAlchemyTutorStudentRepository(session).create(entry)
    await SqlAlchemyStudentInvitationRepository(session).create(invitation)
    await SqlAlchemyWorkspaceRepository(session).create(workspace)
    await SqlAlchemyWorkspaceMembershipRepository(session).create(
        WorkspaceMembership(workspace_id=workspace.id, tutor_student_id=entry.id)
    )
    await SQLAlchemyHomeworkRepository(session).save(homework)
    await SqlAlchemyLessonRepository(session).create(lesson)
    await SqlAlchemyMaterialCategoryRepository(session).create(category)
    await SqlAlchemyMaterialRepository(session).create(material)
    await session.commit()
    return {
        type(entity): entity
        for entity in (tutor, entry, invitation, workspace, homework, lesson, material, category)
    }


async def change_elsewhere(session: AsyncSession, case: Case, stored: Stored) -> None:
    async with AsyncSession(session.bind) as other:
        repository = case.repository(other)
        entity = await case.load(repository, stored)
        setattr(entity, case.field, case.theirs)
        await repository.update(entity)
        await other.commit()


@every_repository
async def test_refuses_an_entity_read_before_the_change_of_somebody_else(session, stored, case):
    """GIVEN a row that this request has read and another request has changed since
    WHEN this request saves its own change
    THEN it is refused, the other change stays, and after a new read the same change is saved"""
    repository = case.repository(session)
    entity = await case.load(repository, stored)
    await change_elsewhere(session, case, stored)

    setattr(entity, case.field, case.mine)
    with pytest.raises(DataChangedError, match=r"^The data has changed, load it again$"):
        await repository.update(entity)
    await session.rollback()

    current = await case.load(repository, stored)
    assert getattr(current, case.field) == case.theirs
    setattr(current, case.field, case.mine)
    await repository.update(current)
    assert getattr(await case.load(repository, stored), case.field) == case.mine


@every_repository
async def test_saves_one_entity_twice(session, stored, case):
    """GIVEN an entity that this request has read and saved
    WHEN the request changes the same entity again and saves it
    THEN the second change is stored"""
    repository = case.repository(session)
    entity = await case.load(repository, stored)
    setattr(entity, case.field, case.theirs)
    await repository.update(entity)

    setattr(entity, case.field, case.mine)
    await repository.update(entity)

    assert getattr(await case.load(repository, stored), case.field) == case.mine


async def test_a_later_read_in_the_same_session_can_be_saved(session, stored):
    """GIVEN a session that keeps the row it has loaded
    WHEN the user is saved, read again and saved once more
    THEN the second read has the first change and its save is accepted"""
    users = SqlAlchemyUserRepository(session)
    kept = await session.get(UserModel, stored[User].id)
    user = await users.get_by_id(stored[User].id)
    user.full_name = "Ada King"
    await users.update(user)

    again = await users.get_by_id(stored[User].id)

    assert kept.full_name == again.full_name == "Ada King"
    again.bio = "Mathematician"
    await users.update(again)


async def test_a_refused_change_does_not_stay_in_the_session(session, stored):
    """GIVEN a session that keeps the row it has loaded and a change of another request
    WHEN the save is refused and the user is read again in the same session and saved
    THEN the refused change is not in the entity and the save is refused again"""
    users = SqlAlchemyUserRepository(session)
    kept = await session.get(UserModel, stored[User].id)
    user = await users.get_by_id(stored[User].id)
    await change_elsewhere(session, CASES["user"], stored)
    user.full_name = "Ada Byron"
    with pytest.raises(DataChangedError):
        await users.update(user)

    again = await users.get_by_id(stored[User].id)

    assert kept.full_name == again.full_name == "Ada"
    with pytest.raises(DataChangedError):
        await users.update(again)


async def test_refuses_an_entity_whose_row_is_gone(session, stored):
    """GIVEN a user that was deleted after this request has read it
    WHEN the request saves the user
    THEN it is refused and the row does not come back"""
    users = SqlAlchemyUserRepository(session)
    user = await users.get_by_id(stored[User].id)
    await users.delete(user.id)

    with pytest.raises(DataChangedError):
        await users.update(user)

    assert await users.get_by_id(user.id) is None
