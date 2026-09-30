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

## Checks

```bash
uv run ruff check .
uv run mypy src
uv run lint-imports
uv run pytest
```
