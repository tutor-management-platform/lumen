from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from lumen.core.errors import ResourceNotFoundError
from lumen.core.storage import FileStorage, PresignedUpload
from lumen.identity.domain.enums import Role
from lumen.identity.domain.interfaces.security import AccessClaims
from lumen.shared.domain.ids import TutorStudentId
from lumen.workspace.application.dto import HomeworkAccess, StudentHomework
from lumen.workspace.domain.entities import HomeworkSubmission
from lumen.workspace.domain.interfaces.repositories import (
    HomeworkAttachmentRepository,
    HomeworkMaterialRepository,
    HomeworkSubmissionRepository,
)
from lumen.workspace.domain.interfaces.repositories.homework_repo import HomeworkRepository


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
def homework_repo(homework) -> AsyncMock:
    repo = AsyncMock(spec=HomeworkRepository)
    repo.get_by_id.return_value = homework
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
def get_readable_homework(homework, tutor_id) -> AsyncMock:
    return AsyncMock(return_value=HomeworkAccess(homework=homework, tutor_id=tutor_id))


@pytest.fixture
def foreign_homework(get_owned_homework, get_readable_homework, homework) -> None:
    get_owned_homework.side_effect = ResourceNotFoundError("Homework", homework.id)
    get_readable_homework.side_effect = ResourceNotFoundError("Homework", homework.id)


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
