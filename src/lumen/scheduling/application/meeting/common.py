from pydantic import BaseModel


class Meeting(BaseModel):
    meeting_id: str
    url: str
