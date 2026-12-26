from pydantic import BaseModel


class VersionMixin(BaseModel):
    version: int = 1
