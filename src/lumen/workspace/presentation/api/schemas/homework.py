from typing import Self

from pydantic import Field

from lumen.core.schemas.base import BaseSchema, UtcTimestamp
from lumen.shared.domain.ids import HomeworkId, WorkspaceId
from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


class CreateHomeworkRequest(BaseSchema):
    workspace_id: WorkspaceId
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(max_length=10000)
    due_date: UtcTimestamp | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkRequest(BaseSchema):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: UtcTimestamp | None = None
    status: HomeworkStatus | None = None


class HomeworkResponse(BaseSchema):
    id: HomeworkId
    workspace_id: WorkspaceId
    title: str
    description: str
    due_date: UtcTimestamp | None
    status: HomeworkStatus
    created_at: UtcTimestamp
    updated_at: UtcTimestamp

    @classmethod
    def of(cls, item: Homework) -> Self:
        return cls(
            id=item.id,
            workspace_id=item.workspace_id,
            title=item.title,
            description=item.description,
            due_date=item.due_date,
            status=item.status,
            created_at=item.created_at,
            updated_at=item.updated_at,
        )
