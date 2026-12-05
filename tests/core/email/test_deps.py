from fastapi import Request

from lumen.core.email.deps import get_email_sender
from lumen.main import create_app


async def test_hands_out_the_sender_the_app_started_with(settings):
    app = create_app(settings)

    async with app.router.lifespan_context(app):
        request = Request({"type": "http", "app": app})

        assert get_email_sender(request) is app.state.email
