from pydantic import BaseModel

from lumen.shared.domain.ids import UserId


class SyncLessonCalendar(BaseModel):
    tutor_id: UserId


class SetUpCalendar(BaseModel):
    pass
