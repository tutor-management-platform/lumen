from datetime import UTC, datetime

from lumen.student.application.emails import invitation_email, invitation_links

EXPIRES = datetime(2026, 12, 11, 10, 0, tzinfo=UTC)


def build(tutor_name: str = "Iryna Melnyk"):
    return invitation_email(
        to="anna@example.com",
        tutor_name=tutor_name,
        accept_link="http://localhost:5173/invitations/abc",
        decline_link="http://localhost:5173/invitations/abc?decline=1",
        expires_at=EXPIRES,
    )


# GIVEN an invitation from a tutor to a student
# WHEN its email is built
# THEN the subject names the tutor, and the email goes to the student
def test_names_the_tutor_in_the_subject():
    message = build()

    assert message.subject == "Iryna Melnyk invited you to Lumen"
    assert message.to == "anna@example.com"


# GIVEN an invitation with a link to accept and a link to decline
# WHEN its email is built
# THEN both links are in the text body and in the HTML body
def test_both_bodies_carry_the_accept_and_decline_links():
    message = build()

    for body in (message.text, message.html):
        assert "http://localhost:5173/invitations/abc" in body
        assert "http://localhost:5173/invitations/abc?decline=1" in body


# GIVEN an invitation from a tutor
# WHEN its email is built
# THEN the hidden preview line names the tutor
def test_the_inbox_preview_names_the_tutor():
    message = build()

    preview = message.html.split('<div style="display:none', 1)[1].split("</div>", 1)[0]
    assert "Iryna Melnyk" in preview


# GIVEN a tutor whose name contains HTML tags
# WHEN the email is built
# THEN the name is escaped in the HTML body and stays as it is in the text body
def test_escapes_the_tutor_name_in_html():
    message = build(tutor_name="<b>Eve</b>")

    assert "&lt;b&gt;Eve&lt;/b&gt;" in message.html
    assert "<b>Eve</b>" not in message.html
    assert "<b>Eve</b>" in message.text


# GIVEN an invitation with an expiry date
# WHEN its email is built
# THEN both bodies show this date
def test_states_the_expiry_date():
    message = build()

    assert "11 December 2026" in message.text
    assert "11 December 2026" in message.html


# GIVEN a frontend address with a slash at the end and a token
# WHEN the links are built
# THEN both lead to the invitation page of the frontend, and one of them declines
def test_links_point_at_the_frontend_invitation_page():
    assert invitation_links("https://lumenapp.lol/", "abc") == (
        "https://lumenapp.lol/invitations/abc",
        "https://lumenapp.lol/invitations/abc?decline=1",
    )
