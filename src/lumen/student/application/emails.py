from datetime import datetime
from pathlib import Path

from lumen.core.email import EmailMessage, EmailRenderer
from lumen.student.domain.invitation import StudentInvitation

_renderer = EmailRenderer(Path(__file__).parent / "templates")


def invitation_email(
    *, to: str, tutor_name: str, accept_link: str, decline_link: str, expires_at: datetime
) -> EmailMessage:
    text, html = _renderer.render(
        "invitation",
        tutor_name=tutor_name,
        accept_link=accept_link,
        decline_link=decline_link,
        expires_on=f"{expires_at.day} {expires_at:%B %Y}",
    )
    return EmailMessage(to=to, subject=f"{tutor_name} invited you to Lumen", text=text, html=html)


def invitation_links(frontend_url: str, token: str) -> tuple[str, str]:
    accept = f"{frontend_url.rstrip('/')}/invitations/{token}"
    return accept, f"{accept}?decline=1"


def issue_invitation_email(
    invitation: StudentInvitation, token: str, tutor_name: str, frontend_url: str
) -> EmailMessage:
    accept_link, decline_link = invitation_links(frontend_url, token)
    return invitation_email(
        to=invitation.email,
        tutor_name=tutor_name,
        accept_link=accept_link,
        decline_link=decline_link,
        expires_at=invitation.expires_at,
    )
