import logging

from lumen.core.email.message import EmailMessage
from lumen.core.email.sender import EmailSender

log = logging.getLogger(__name__)


class LogEmailSender(EmailSender):
    async def send(self, message: EmailMessage) -> None:
        log.warning(
            "email not sent (EMAIL_BACKEND=log) to %s: %s\n%s",
            message.to,
            message.subject,
            message.text,
        )
