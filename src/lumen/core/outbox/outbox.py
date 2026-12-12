from abc import abstractmethod
from typing import Protocol
from uuid import UUID

from pydantic import BaseModel


class Outbox(Protocol):
    @abstractmethod
    async def enqueue(self, aggregate_id: UUID, event: BaseModel) -> None: ...
