from pydantic import AwareDatetime, BaseModel

from lumen.material.application.dto import MaterialSummary


class WorkspaceMaterialEntry(BaseModel):
    material: MaterialSummary
    attached_at: AwareDatetime
