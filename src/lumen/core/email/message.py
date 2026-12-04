from pydantic import BaseModel, ConfigDict

from lumen.shared.domain.value_objects import Email


class EmailMessage(BaseModel):
    model_config = ConfigDict(frozen=True)

    to: Email
    subject: str
    text: str
    html: str
