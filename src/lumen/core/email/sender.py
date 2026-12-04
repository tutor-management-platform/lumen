from abc import abstractmethod
from typing import Protocol

from lumen.core.email.message import EmailMessage


class EmailSender(Protocol):
    @abstractmethod
    async def send(self, message: EmailMessage) -> None: ...
