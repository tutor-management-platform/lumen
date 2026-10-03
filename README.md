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
connected Google Meet through `GET /api/auth/google/meet`. For that to work, the Google Cloud
project behind `GOOGLE_CLIENT_ID` needs two changes:

1. Enable the Google Meet REST API.
2. Add the `https://www.googleapis.com/auth/meetings.space.created` scope to the OAuth consent
   screen.

The consent flow reuses the login callback, so no new redirect URI is needed. When the flow
ends, the browser lands on `OAUTH_MEET_REDIRECT_URL` with one of these query strings:

- `?meet=connected` when the connection succeeded;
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
