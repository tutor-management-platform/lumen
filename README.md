# Lumen

Tutoring management platform — backend.

Modular monolith on FastAPI. Tutors manage students, schedule lessons, track homework,
handle payments and send notifications.

## Stack

- Python 3.13, FastAPI, Pydantic v2
- SQLAlchemy 2.0 (async) + asyncpg, PostgreSQL 17
- MinIO locally, AWS S3 in deployment — same client, reached through the instance role
- Alembic for migrations
- uv for dependency management
- pytest + Testcontainers for tests

## Running locally

```bash
uv sync                                  # install dependencies
cp .env.example .env                     # fill in the values
docker compose up -d postgres redis minio   # database on 5432, redis on 6379, storage on 9000
uv run alembic upgrade head              # apply migrations
uv run uvicorn lumen.main:create_app --factory --reload   # start the app
```

The `minio` service comes up with the bucket already created — a companion `minio-init`
container makes it and exits. The MinIO console is at http://localhost:9001 with the
credentials from `.env`.

### Running the whole stack in Docker

`docker compose up` runs the app alongside the database and storage. One extra step is
needed for file downloads to work in a browser:

```
127.0.0.1 minio
```

Add that to `/etc/hosts`. Inside compose the app reaches storage as `minio:9000`, and the
links it hands the browser are signed for that hostname — a signed URL is only valid for
the host it was signed for, so the browser has to resolve the same name. `S3_ENDPOINT_URL`
from `.env` is ignored in this mode — compose passes `http://minio:9000` to the app itself.

### Google Meet links

A lesson created without a `meetingUrl` gets its own Google Meet link once the tutor has
turned Google Meet on in Settings → Integrations. For that to work, the Google Cloud project
behind `GOOGLE_CLIENT_ID` needs three changes:

1. Enable the Google Meet REST API.
2. Add the `https://www.googleapis.com/auth/meetings.space.created` scope to the OAuth consent
   screen.
3. Add `<api origin>/api/integrations/GOOGLE/callback` to the authorized redirect URIs of the
   OAuth client, next to the login callback `<api origin>/api/auth/callback/google`.

The Integrations section reads `GET /api/integrations`: one entry per provider with
`connected`, `accountEmail` and one `enabled` flag per permission. Tokens never leave the
backend. A permission is turned on through `GET /api/integrations/GOOGLE/connect?permission=MEET`
(no `permission` asks for all of them at once) and turned off through
`DELETE /api/integrations/GOOGLE/permissions/MEET`. Turning off the last permission revokes the
grant at Google and forgets the stored tokens; the account link stays, so signing in with
Google keeps working. A refresh that Google answers with `invalid_grant` forgets the tokens the
same way.

A permission is one entry in `IntegrationCatalog.build_integration_catalog`
(`identity/application/integrations/catalog.py`) plus one `IntegrationPermission` value: the
catalog maps it to its OAuth scopes, and the endpoints, the consent and the status follow.
A new provider additionally needs an `OAuthConsentClient` in `get_consent_clients` (how its
consent screen is opened and how its callback yields the account and the tokens), a token
revoker in `get_token_revokers`, and its callback URI registered with the provider.

The consent comes back through `GET /api/integrations/{provider}/callback`, separate from the
login callback. Behind a proxy, pin it with `OAUTH_INTEGRATION_REDIRECT_URI`, a template with a
`{provider}` placeholder. When the flow ends, the browser lands on `OAUTH_MEET_REDIRECT_URL`
(the frontend settings page) with one of these query strings:

- `?connected=GOOGLE` when the consent succeeded;
- `?error=cancelled`, `?error=account_conflict` or `?error=oauth_failed` when it did not.

Meeting spaces keep the account's default access type: Google does not let personal accounts
change it through the API. For a personal account the default is `RESTRICTED`: the tutor who
created the space joins directly, everyone else asks to join and waits until the tutor admits
them. For a Google Workspace account the default is whatever the workspace admin configured. If Google is down or the grant was revoked, the lesson is still created, only
without a link. Calendar access is never requested.

## Checks

```bash
uv run ruff check .
uv run mypy src
uv run lint-imports
uv run pytest
```
