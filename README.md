# Lumen

Tutoring management platform — backend.

Modular monolith on FastAPI. Tutors manage students, schedule lessons, track homework,
handle payments and send notifications.

## Stack

- Python 3.13, FastAPI, Pydantic v2
- SQLAlchemy 2.0 (async) + asyncpg, PostgreSQL 17
- Alembic for migrations
- uv for dependency management
- pytest + Testcontainers for tests

## Running locally

```bash
uv sync                                  # install dependencies
cp .env.example .env                     # fill in the values
docker compose up -d postgres            # start the database on port 5432
uv run alembic upgrade head              # apply migrations
uv run uvicorn lumen.main:create_app --factory --reload   # start the app
```

Alternatively `docker compose up` runs the app and the database together.

## Checks

```bash
uv run ruff check .
uv run mypy src
uv run lint-imports
uv run pytest
```
