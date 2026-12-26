import re
from uuid import uuid4

PUBLIC = {
    "GET /health",
    "GET /api/auth/google",
    "GET /api/auth/callback/google",
    "POST /api/auth/google/signup",
    "POST /api/auth/register",
    "POST /api/auth/login",
    "POST /api/auth/refresh",
    "POST /api/auth/logout",
    "POST /api/auth/password-reset/request",
    "POST /api/auth/password-reset/confirm",
    "GET /api/integrations/{provider}/callback",
    "GET /api/invitations/{token}",
    "POST /api/invitations/{token}/decline",
}


# GIVEN the list of public routes
# WHEN every route is requested without a session
# THEN only the public ones answer with a status other than 401
async def test_every_other_route_requires_a_session(app, client):
    answered_without_session = set()
    operations = [
        (method.upper(), path) for path, item in app.openapi()["paths"].items() for method in item
    ]

    for method, path in operations:
        url = re.sub(r"\{[^}]+\}", str(uuid4()), path)
        if (await client.request(method, url)).status_code != 401:
            answered_without_session.add(f"{method} {path}")

    assert len(operations) > 80
    assert answered_without_session == PUBLIC
