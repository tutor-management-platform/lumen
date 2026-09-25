from datetime import datetime

from pydantic import BaseModel, Field

from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


class CreateHomeworkCommand(BaseModel):
    workspace_id: WorkspaceId
    title: str = Field(max_length=255)
    description: str = Field(max_length=10000)
    due_date: datetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkCommand(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: datetime | None = None
    status: HomeworkStatus | None = None
