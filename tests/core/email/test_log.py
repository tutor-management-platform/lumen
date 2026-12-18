from lumen.core.email import EmailMessage, LogEmailSender


async def test_writes_the_message_to_the_log(caplog):
    message = EmailMessage(
        to="anna@example.com",
        subject="Invitation",
        text="Open the link",
        html="<p>Open the link</p>",
    )

    await LogEmailSender().send(message)

    assert "anna@example.com" in caplog.text
    assert "Invitation" in caplog.text
    assert "Open the link" in caplog.text
