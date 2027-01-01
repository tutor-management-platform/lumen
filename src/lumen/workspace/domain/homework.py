from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.shared.domain.enums import CaseInsensitiveStrEnum
from lumen.shared.domain.ids import HomeworkId, TutorStudentId, UserId, WorkspaceId
from lumen.shared.domain.mixins import TimestampMixin, utcnow
from lumen.shared.errors import InvalidStateError


class HomeworkStatus(CaseInsensitiveStrEnum):
    TODO = "TODO"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"


class Homework(TimestampMixin):
    model_config = ConfigDict(from_attributes=True, validate_assignment=True)

    id: HomeworkId = Field(default_factory=lambda: HomeworkId(uuid4()))
    workspace_id: WorkspaceId
    title: str
    description: str
    due_date: AwareDatetime | None = None
    status: HomeworkStatus = HomeworkStatus.TODO

    def update(
        self,
        title: str,
        description: str,
        due_date: AwareDatetime | None,
        status: HomeworkStatus,
    ) -> None:
        self.title = title
        self.description = description
        self.due_date = due_date
        self.status = status
        self.updated_at = utcnow()

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Homework):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


class HomeworkToReview(BaseModel):
    model_config = ConfigDict(frozen=True)

    homework: Homework
    tutor_student_ids: list[TutorStudentId]


class HomeworkAccess(BaseModel):
    model_config = ConfigDict(frozen=True)

    homework: Homework
    tutor_id: UserId


class StudentHomework(HomeworkAccess):
    tutor_student_id: TutorStudentId
    workspace_active: bool

    def ensure_writable(self) -> None:
        if not self.workspace_active:
            raise InvalidStateError("Workspace is archived")
