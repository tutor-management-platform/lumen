from pydantic import AwareDatetime, BaseModel

from lumen.material.application.materials import MaterialSummary


class WorkspaceMaterialEntry(BaseModel):
    material: MaterialSummary
    attached_at: AwareDatetime
