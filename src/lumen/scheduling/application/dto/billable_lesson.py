from pydantic import AwareDatetime, BaseModel, ConfigDict

from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money


class BillableLesson(BaseModel):
    model_config = ConfigDict(frozen=True)

    lesson_id: LessonId
    workspace_id: WorkspaceId
    scheduled_start: AwareDatetime
    price: Money
    excused: frozenset[TutorStudentId] = frozenset()
