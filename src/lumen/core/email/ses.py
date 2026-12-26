import logging

from lumen.core.config import Settings
from lumen.core.email.message import EmailMessage
from lumen.core.email.sender import EmailSender
from lumen.core.email.ses_client import SesClient
from lumen.shared.errors import ExternalServiceError

log = logging.getLogger(__name__)


class SesEmailSender(EmailSender):
    def __init__(self, client: SesClient, settings: Settings) -> None:
        self._client = client
        self._sender = settings.email_from

    async def send(self, message: EmailMessage) -> None:
        try:
            await self._client.send_email(
                sender=self._sender,
                to=message.to,
                subject=message.subject,
                text=message.text,
                html=message.html,
            )
        except ExternalServiceError as error:
            log.warning("email to @%s failed: %s", message.to.rpartition("@")[2], error)
            raise
