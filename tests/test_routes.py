import re
from uuid import uuid4

PUBLIC = {
    "GET /health",
    "GET /api/v1/auth/google",
    "GET /api/v1/auth/callback/google",
    "POST /api/v1/auth/google/signup",
    "POST /api/v1/auth/register",
    "POST /api/v1/auth/login",
    "POST /api/v1/auth/refresh",
    "POST /api/v1/auth/logout",
    "POST /api/v1/auth/password-reset/request",
    "POST /api/v1/auth/password-reset/confirm",
    "GET /api/v1/integrations/{provider}/callback",
    "GET /api/v1/invitations/{token}",
    "POST /api/v1/invitations/{token}/decline",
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
