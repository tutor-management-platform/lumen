from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.shared.domain.ids import WorkspaceId
from lumen.workspace.domain.enums.homework_status import HomeworkStatus


class CreateHomeworkCommand(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    workspace_id: WorkspaceId
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(max_length=10000)
    due_date: AwareDatetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO


class UpdateHomeworkCommand(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    due_date: AwareDatetime | None = None
    status: HomeworkStatus | None = None
