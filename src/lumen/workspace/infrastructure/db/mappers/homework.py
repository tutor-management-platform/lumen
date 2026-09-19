from typing import Any

from lumen.core.db.mapper import BaseMapper

from lumen.workspace.domain.entities.homework import Homework
from lumen.workspace.domain.enums.homework_status import HomeworkStatus
from lumen.workspace.infrastructure.db.models.homework import HomeworkModel
from lumen.shared.domain.ids import HomeworkId, WorkspaceId


class HomeworkMapper(BaseMapper[Homework, HomeworkModel]):
    def __init__(self) -> None:
        super().__init__(Homework, HomeworkModel)

    def to_domain(self, model: HomeworkModel) -> Homework:
        return Homework(
            id=HomeworkId(model.id),
            workspace_id=WorkspaceId(model.workspace_id),
            title=model.title,
            description=model.description,
            due_date=model.due_date,
            status=HomeworkStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Homework) -> dict[str, Any]:
        return {
            "id": entity.id,
            "workspace_id": entity.workspace_id,
            "title": entity.title,
            "description": entity.description,
            "due_date": entity.due_date,
            "status": entity.status.value,
            "created_at": entity.created_at,
            "updated_at": entity.updated_at,
        }


homework_mapper = HomeworkMapper()
