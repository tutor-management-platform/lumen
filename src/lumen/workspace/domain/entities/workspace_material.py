from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from lumen.shared.domain.ids import MaterialId, WorkspaceId
from lumen.shared.domain.mixins import utcnow


class WorkspaceMaterial(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    workspace_id: WorkspaceId
    material_id: MaterialId
    attached_at: AwareDatetime = Field(default_factory=utcnow)
