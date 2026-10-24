from pydantic import BaseModel, ConfigDict

from lumen.shared.domain.ids import UserId, WorkspaceMembershipId
from lumen.workspace.domain.entities.homework import Homework


class HomeworkAccess(BaseModel):
    model_config = ConfigDict(frozen=True)

    homework: Homework
    tutor_id: UserId


class StudentHomework(HomeworkAccess):
    membership_id: WorkspaceMembershipId
