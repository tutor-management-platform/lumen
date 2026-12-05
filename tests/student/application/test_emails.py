from datetime import UTC, datetime

from lumen.student.application.emails import invitation_email

EXPIRES = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def build(tutor_name: str = "Iryna Melnyk"):
    return invitation_email(
        to="anna@example.com",
        tutor_name=tutor_name,
        accept_link="http://localhost:5173/invitations/abc",
        decline_link="http://localhost:5173/invitations/abc?decline=1",
        expires_at=EXPIRES,
    )


def test_names_the_tutor_in_the_subject():
    message = build()

    assert message.subject == "Iryna Melnyk invited you to Lumen"
    assert message.to == "anna@example.com"


def test_both_bodies_carry_the_accept_and_decline_links():
    message = build()

    for body in (message.text, message.html):
        assert "http://localhost:5173/invitations/abc" in body
        assert "http://localhost:5173/invitations/abc?decline=1" in body


def test_the_inbox_preview_names_the_tutor():
    message = build()

    preview = message.html.split('<div style="display:none', 1)[1].split("</div>", 1)[0]
    assert "Iryna Melnyk" in preview


def test_escapes_the_tutor_name_in_html():
    message = build(tutor_name="<b>Eve</b>")

    assert "&lt;b&gt;Eve&lt;/b&gt;" in message.html
    assert "<b>Eve</b>" not in message.html
    assert "<b>Eve</b>" in message.text


def test_html_carries_the_automated_message_footer():
    message = build()

    assert "Replies to this address are not read" in message.html
    assert "Replies to this address are not read" in message.text


def test_states_the_expiry_date():
    message = build()

    assert "11 December 2026" in message.text
    assert "11 December 2026" in message.html


def test_links_point_at_the_frontend_invitation_page():
    from lumen.student.application.emails import invitation_links

    assert invitation_links("https://lumenapp.lol/", "abc") == (
        "https://lumenapp.lol/invitations/abc",
        "https://lumenapp.lol/invitations/abc?decline=1",
    )
