import jinja2
import pytest

from lumen.core.email import EmailRenderer


@pytest.fixture
def renderer(tmp_path) -> EmailRenderer:
    (tmp_path / "greeting.txt").write_text("Hello {{ name }}")
    (tmp_path / "greeting.html").write_text(
        '{% extends "base.html" %}'
        "{% block preview %}Say hi to {{ name }}{% endblock %}"
        "{% block content %}<p>Hello {{ name }}</p>{% endblock %}"
    )
    return EmailRenderer(tmp_path)


# GIVEN a template with a text file and an HTML file
# WHEN it is rendered with a name
# THEN both results contain the name
def test_renders_the_text_and_html_pair(renderer):
    text, html = renderer.render("greeting", name="Anna")

    assert text == "Hello Anna"
    assert "<p>Hello Anna</p>" in html


# GIVEN a value that contains HTML tags
# WHEN the template is rendered with it
# THEN the value is escaped in the HTML and stays as it is in the text
def test_escapes_html_but_not_text(renderer):
    text, html = renderer.render("greeting", name="<b>Eve</b>")

    assert text == "Hello <b>Eve</b>"
    assert "&lt;b&gt;Eve&lt;/b&gt;" in html
    assert "<b>Eve</b>" not in html


# GIVEN an HTML template that extends the base layout
# WHEN it is rendered
# THEN the result contains the footer of the layout
def test_html_extends_the_shared_layout(renderer):
    _, html = renderer.render("greeting", name="Anna")

    assert "Replies to this address are not read" in html


# GIVEN a template with a preview line
# WHEN it is rendered
# THEN the preview is inside a hidden element
def test_the_preview_line_is_hidden_from_the_body(renderer):
    _, html = renderer.render("greeting", name="Anna")

    assert '<div style="display:none' in html
    assert "Say hi to Anna" in html.split('<div style="display:none', 1)[1].split("</div>", 1)[0]


# GIVEN a template that uses a name
# WHEN it is rendered without this name
# THEN an error is raised instead of an email with a gap
def test_a_missing_variable_fails(renderer):
    with pytest.raises(jinja2.UndefinedError):
        renderer.render("greeting")
