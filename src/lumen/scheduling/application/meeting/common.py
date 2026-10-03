from pydantic import BaseModel


class Meeting(BaseModel):
    space_name: str
    url: str
