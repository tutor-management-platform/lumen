from datetime import datetime
from typing import Protocol

from pydantic import AwareDatetime, BaseModel, ConfigDict

from lumen.shared.domain.ids import LessonId, TutorStudentId, WorkspaceId
from lumen.shared.domain.value_objects import Money


class ChargeableLesson(Protocol):
    @property
    def lesson_id(self) -> LessonId: ...

    @property
    def workspace_id(self) -> WorkspaceId: ...

    @property
    def scheduled_start(self) -> datetime: ...

    @property
    def price(self) -> Money: ...

    @property
    def excused(self) -> frozenset[TutorStudentId]: ...


class MembershipPeriod(Protocol):
    @property
    def workspace_id(self) -> WorkspaceId: ...

    @property
    def tutor_student_id(self) -> TutorStudentId: ...

    @property
    def added_at(self) -> datetime: ...

    @property
    def removed_at(self) -> datetime | None: ...


class Charge(BaseModel):
    model_config = ConfigDict(frozen=True)

    lesson_id: LessonId
    tutor_student_id: TutorStudentId
    amount: Money
    charged_at: AwareDatetime
