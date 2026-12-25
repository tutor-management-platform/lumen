from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.identity.application.ports import AccessClaims
from lumen.identity.domain.ports import UserRepository
from lumen.identity.domain.user import Role, User
from lumen.shared.domain.ids import TutorStudentId
from lumen.shared.pagination import Page
from lumen.student.domain.ports import TutorStudentRepository
from lumen.workspace.domain.homework import HomeworkAccess, StudentHomework
from lumen.workspace.domain.ports import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
    HomeworkRepository,
    HomeworkSubmissionRepository,
    WorkspaceMaterialRepository,
    WorkspaceMembershipRepository,
    WorkspaceRepository,
)
from lumen.workspace.domain.submission import HomeworkSubmission


@pytest.fixture
def workspace_repo(workspace) -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceRepository)
    repo.get_for_tutor.return_value = workspace
    repo.get_for_student.return_value = workspace
    return repo


@pytest.fixture
def foreign_workspace(workspace_repo, workspace) -> None:
    hidden = ResourceNotFoundError("Workspace", workspace.id)
    workspace_repo.get_for_tutor.side_effect = hidden
    workspace_repo.get_for_student.side_effect = hidden


@pytest.fixture
def membership_repo() -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceMembershipRepository)
    repo.get_active.return_value = None
    repo.list_active.return_value = []
    return repo


@pytest.fixture
def attachment_repo() -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceMaterialRepository)
    repo.exists.return_value = False
    repo.list_by_workspace.return_value = Page(items=[], total=0)
    return repo


@pytest.fixture
def get_material(material) -> AsyncMock:
    return AsyncMock(return_value=material)


@pytest.fixture
def get_materials_by_ids() -> AsyncMock:
    return AsyncMock(return_value=[])


@pytest.fixture
def tutor_student_repo(roster_entry) -> AsyncMock:
    repo = AsyncMock(spec=TutorStudentRepository)
    repo.get_for_tutor.return_value = roster_entry
    repo.get_by_ids.return_value = [roster_entry]
    return repo


@pytest.fixture
def make_student():
    def build(**overrides) -> User:
        defaults = {
            "id": uuid4(),
            "full_name": "John Doe",
            "email": "john@lumen.io",
            "password_hash": "hashed",
            "photo_url": None,
            "role": Role.STUDENT,
        }
        return User(**(defaults | overrides))

    return build


@pytest.fixture
def student_user(make_student, student_id) -> User:
    return make_student(id=student_id)


@pytest.fixture
def user_repo(student_user) -> AsyncMock:
    repo = AsyncMock(spec=UserRepository)
    repo.get_by_id.return_value = student_user
    repo.get_by_ids.return_value = [student_user]
    return repo


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


def presigned(prefix: str, filename: str, *_args) -> PresignedUpload:
    return PresignedUpload(
        key=f"{prefix}/{filename}",
        url=f"https://storage.test/{prefix}/{filename}",
        required_headers={"Content-Type": "application/pdf"},
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )


@pytest.fixture
def storage() -> AsyncMock:
    storage = AsyncMock(spec=FileStorage)
    storage.generate_presigned_upload_url.side_effect = presigned
    storage.generate_presigned_download_url.return_value = "https://storage.test/download"
    storage.list_object_keys.return_value = []
    return storage


@pytest.fixture
def homework_repo(homework, student_homework) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkRepository)
    repo.get_for_tutor.return_value = homework
    repo.get_for_student.return_value = student_homework
    return repo


@pytest.fixture
def homework_attachment_repo() -> AsyncMock:
    repo = AsyncMock(spec=HomeworkAttachmentRepository)
    repo.get.return_value = None
    repo.list_by_homework.return_value = []
    return repo


@pytest.fixture
def homework_material_repo() -> AsyncMock:
    repo = AsyncMock(spec=HomeworkMaterialRepository)
    repo.exists.return_value = False
    repo.list_by_homework.return_value = []
    return repo


@pytest.fixture
def get_owned_homework(homework) -> AsyncMock:
    return AsyncMock(return_value=homework)


@pytest.fixture
def tutor_claims(tutor_id) -> AccessClaims:
    return AccessClaims(user_id=tutor_id, role=Role.TUTOR)


@pytest.fixture
def student_claims(student_id) -> AccessClaims:
    return AccessClaims(user_id=student_id, role=Role.STUDENT)


@pytest.fixture
def get_tutor_student_ids(roster_entry) -> AsyncMock:
    return AsyncMock(return_value=[roster_entry.id])


@pytest.fixture
def get_readable_homework(homework, tutor_id) -> AsyncMock:
    return AsyncMock(return_value=HomeworkAccess(homework=homework, tutor_id=tutor_id))


@pytest.fixture
def foreign_homework(homework_repo, get_owned_homework, get_readable_homework, homework) -> None:
    hidden = ResourceNotFoundError("Homework", homework.id)
    homework_repo.get_for_tutor.side_effect = hidden
    homework_repo.get_for_student.side_effect = hidden
    get_owned_homework.side_effect = hidden
    get_readable_homework.side_effect = hidden


@pytest.fixture
def student_homework(homework, tutor_id) -> StudentHomework:
    return StudentHomework(
        homework=homework,
        tutor_id=tutor_id,
        tutor_student_id=TutorStudentId(uuid4()),
        workspace_active=True,
    )


@pytest.fixture
def get_student_homework(student_homework) -> AsyncMock:
    return AsyncMock(return_value=student_homework)


@pytest.fixture
def outsider(get_student_homework, homework) -> None:
    get_student_homework.side_effect = ResourceNotFoundError("Homework", homework.id)


@pytest.fixture
def submission(student_homework) -> HomeworkSubmission:
    return HomeworkSubmission(
        homework_id=student_homework.homework.id,
        tutor_student_id=student_homework.tutor_student_id,
    )


@pytest.fixture
def submission_repo(submission) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkSubmissionRepository)
    repo.get.return_value = submission
    repo.get_attachment.return_value = None
    repo.list_attachments.return_value = []
    repo.has_work.return_value = False
    return repo
