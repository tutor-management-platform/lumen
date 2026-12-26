import logging

from lumen.core.email import EmailMessage, LogEmailSender


# GIVEN the sender that writes emails to the log
# WHEN a message is sent
# THEN its address, subject and text are in the log
async def test_writes_the_message_to_the_log(caplog):
    message = EmailMessage(
        to="anna@example.com",
        subject="Invitation",
        text="Open the link",
        html="<p>Open the link</p>",
    )

    with caplog.at_level(logging.INFO):
        await LogEmailSender().send(message)

    assert "anna@example.com" in caplog.text
    assert "Invitation" in caplog.text
    assert "Open the link" in caplog.text
