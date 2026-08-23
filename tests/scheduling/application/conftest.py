from unittest.mock import AsyncMock

import pytest

from lumen.core.db.uow import UnitOfWork
from lumen.scheduling.domain.interfaces.repositories import LessonRepository
from lumen.workspace.application.usecases import GetWorkspaceUseCase
from lumen.workspace.domain.interfaces.repositories import WorkspaceRepository


@pytest.fixture
def uow() -> AsyncMock:
    return AsyncMock(spec=UnitOfWork)


@pytest.fixture
def lesson_repo(lesson) -> AsyncMock:
    repo = AsyncMock(spec=LessonRepository)
    repo.get_by_id.return_value = lesson
    return repo


@pytest.fixture
def workspace_repo(workspace) -> AsyncMock:
    repo = AsyncMock(spec=WorkspaceRepository)
    repo.get_by_id.return_value = workspace
    return repo


@pytest.fixture
def get_workspace(workspace_repo) -> GetWorkspaceUseCase:
    return GetWorkspaceUseCase(workspace_repo)
