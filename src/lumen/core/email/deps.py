from typing import Annotated

from fastapi import Depends, Request

from lumen.core.email.sender import EmailSender


def get_email_sender(request: Request) -> EmailSender:
    sender: EmailSender = request.app.state.email
    return sender


EmailSenderDep = Annotated[EmailSender, Depends(get_email_sender)]
