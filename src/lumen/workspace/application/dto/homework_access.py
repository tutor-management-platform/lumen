from pydantic import BaseModel, ConfigDict

from lumen.core.errors import InvalidStateError
from lumen.shared.domain.ids import TutorStudentId, UserId
from lumen.workspace.domain.entities.homework import Homework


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
