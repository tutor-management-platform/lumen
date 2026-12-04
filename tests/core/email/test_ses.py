import pytest

from lumen.core.email import EmailMessage, SesEmailSender
from lumen.core.errors import ExternalServiceError


class FakeSesClient:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, str]] = []

    async def send_email(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error


def build_sender(settings, client: FakeSesClient) -> SesEmailSender:
    configured = settings.model_copy(update={"email_from": "Lumen <no-reply@lumenapp.lol>"})
    return SesEmailSender(client, configured)


MESSAGE = EmailMessage(
    to="anna@example.com",
    subject="Invitation",
    text="Open the link",
    html="<p>Open the link</p>",
)


async def test_sends_the_message_from_the_configured_sender(settings):
    client = FakeSesClient()

    await build_sender(settings, client).send(MESSAGE)

    assert client.calls == [
        {
            "sender": "Lumen <no-reply@lumenapp.lol>",
            "to": "anna@example.com",
            "subject": "Invitation",
            "text": "Open the link",
            "html": "<p>Open the link</p>",
        }
    ]


async def test_a_failed_send_is_raised_to_the_caller(settings):
    sender = build_sender(settings, FakeSesClient(ExternalServiceError("MessageRejected")))

    with pytest.raises(ExternalServiceError):
        await sender.send(MESSAGE)


async def test_logs_the_recipient_domain_not_the_address(settings, caplog):
    sender = build_sender(settings, FakeSesClient(ExternalServiceError("MessageRejected")))

    with pytest.raises(ExternalServiceError):
        await sender.send(MESSAGE)

    assert "example.com" in caplog.text
    assert "MessageRejected" in caplog.text
    assert "anna@" not in caplog.text
