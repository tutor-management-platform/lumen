from typing import Any

from lumen.core.db.mapper import BaseMapper
from lumen.shared.domain.value_objects import Money
from lumen.workspace.domain.entities import Workspace, WorkspaceMaterial, WorkspaceMembership
from lumen.workspace.domain.enums import WorkspaceStatus
from lumen.workspace.infrastructure.db.models import (
    WorkspaceMaterialModel,
    WorkspaceMembershipModel,
    WorkspaceModel,
)


class WorkspaceMapper(BaseMapper[Workspace, WorkspaceModel]):
    def __init__(self) -> None:
        super().__init__(Workspace, WorkspaceModel)

    def to_domain(self, model: WorkspaceModel) -> Workspace:
        return Workspace(
            id=model.id,
            tutor_id=model.tutor_id,
            name=model.name,
            description=model.description,
            lesson_price=Money.of(model.lesson_price, model.currency),
            status=WorkspaceStatus(model.status),
            created_at=model.created_at,
            updated_at=model.updated_at,
        )

    def to_dict(self, entity: Workspace) -> dict[str, Any]:
        price = entity.lesson_price
        return super().to_dict(entity) | {
            "lesson_price": price.amount if price else None,
            "currency": price.currency if price else None,
            "status": entity.status.value,
        }


workspace_mapper = WorkspaceMapper()
membership_mapper = BaseMapper(WorkspaceMembership, WorkspaceMembershipModel)
workspace_material_mapper = BaseMapper(WorkspaceMaterial, WorkspaceMaterialModel)
