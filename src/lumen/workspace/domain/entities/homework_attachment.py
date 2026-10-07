from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from uuid6 import uuid7

from lumen.shared.domain.ids import HomeworkAttachmentId, HomeworkId, MaterialId
from lumen.shared.domain.mixins import utcnow
from lumen.workspace.domain.entities.attachment import Attachment


class HomeworkAttachment(Attachment):
    id: HomeworkAttachmentId = Field(default_factory=lambda: HomeworkAttachmentId(uuid7()))
    homework_id: HomeworkId
    created_at: AwareDatetime = Field(default_factory=utcnow)


class HomeworkMaterial(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    homework_id: HomeworkId
    material_id: MaterialId
    attached_at: AwareDatetime = Field(default_factory=utcnow)
