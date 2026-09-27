from pydantic import AwareDatetime, BaseModel

from lumen.material.domain.entities import Material


class WorkspaceMaterialEntry(BaseModel):
    material: Material
    attached_at: AwareDatetime
