# Lumen

Tutoring platform backend. Modular monolith: Python 3.13, FastAPI, SQLAlchemy 2.0 async, PostgreSQL 17, uv.

## Working rules

- Follow KISS, DRY, YAGNI. No abstraction without a second caller, no constant for a one-off value, no option nobody asked for.
- Talk to the user in Russian. Code, identifiers and commit messages stay English.
- No docstrings, no explanatory comments. Only directives: `# noqa`, `# type: ignore`, `# pragma: no cover`. The "why" belongs in the commit message. After deleting a docstring run `uv run ruff format .`.
- The one exception is tests: every test function has a comment of three lines above it and above its decorators, `# GIVEN` the state that matters, `# WHEN` one action, `# THEN` what the test asserts. It is not a docstring inside the function. Fixtures and helpers have none. `tests/test_descriptions.py` fails when a test has no such comment.
- Small, frequent conventional commits. Never mention Claude/AI, never add `Co-Authored-By`.
- Every feature ships with tests. No feature is done until `ruff`, `mypy`, `lint-imports` and `pytest` are green.

## Architecture

Clean architecture inside each module: `src/lumen/<module>/{domain,application,infrastructure,presentation}`.
Modules: `dashboard` (`application` and `presentation` only), `finance`, `identity`, `material`, `scheduling`, `student`, `workspace`. Shared: `core` (config, db, error handlers, deps), `shared` (ids, errors, cross-module value objects).

| Layer | Holds | May import |
|---|---|---|
| `domain` | topic files (`payment.py`) with enums, value objects, entities, exceptions; repository interfaces in `ports.py` | stdlib, `shared` |
| `application` | topic files (`payments.py`) with DTO commands and use cases (callable classes); ports to external services with their DTOs in `ports.py` | `domain`, `core` |
| `infrastructure` | SQLAlchemy models in `models.py`, mappers and repository impls in `repositories.py`, security adapters, external service adapters | `domain`, `application`, `core` |
| `presentation` | FastAPI routers in `v1.py`, API schemas in `schemas.py`, DI dependencies in `dependencies.py` | `application`, `core` |

New code goes into the topic file of its layer; a file becomes a package only when it grows past roughly 300–400 lines. `__init__.py` files stay empty, except `presentation/__init__.py`, which re-exports the router and the dependencies other modules use.

The import rules are contracts in `pyproject.toml` (`[tool.importlinter]`), and `uv run lint-imports` checks them. Imports go only down these lists:

- inside a module: `presentation`, `infrastructure`, `application`, `domain`;
- between modules: `dashboard`, `finance`, `scheduling`, `workspace`, then `material` and `student`, then `identity`, `core`, `shared`. `material` and `student` do not import each other.

Three more rules are checked:

- `domain` does not import `core`, FastAPI, SQLAlchemy or the domain of another module, also not through a third file;
- a module does not import the `infrastructure` or the `domain/ports.py` of another module;
- a module takes the dependencies of another module only from its `presentation/__init__.py`.

A new module, or a new package inside a module, fails the check until the contracts name it. When the check fails, fix the import and do not add an exception.

Dependencies point inward — `domain` knows nothing about SQLAlchemy, FastAPI or other modules. Cross-module access goes through the other module's public use cases, never its tables or repositories.

Use case shape: `@dataclass(frozen=True, slots=True)` with `UnitOfWork` + repositories/ports as fields and no hand-written `__init__`; a value derived from a field is a property or is computed where it is used. `async def __call__` does the work, raises `shared.errors` types, commits through the UoW. HTTP schemas live in `presentation/schemas.py` and never leak into `application`. A paged list is one repository method that returns `Page[T]` through `core.db.pagination.fetch_page` with a unique last sort key; only `presentation` builds `PageResponse`.

Tenant isolation: a use case that takes an id from the client loads the resource with the repository's `get_for_tutor(tutor_id, id)` or `get_for_student(tutor_student_ids, id)`. The owner is a condition of the query, and no row raises `ResourceNotFoundError`, so a foreign id is indistinguishable from a missing one. No use case compares `tutor_id` after loading. `get_by_id` is only for ids that do not come from a client, such as an outbox message.

## Tests

`tests/` mirrors `src/lumen/` one-to-one — `src/lumen/finance/application/payments.py` → `tests/finance/application/test_payments.py`.

- domain/application: pure unit tests with fakes, no DB.
- infrastructure/presentation: hit Postgres via Testcontainers. Any test that depends, directly or through other fixtures, on the `postgres` or `redis` container is auto-marked `integration` (see `tests/conftest.py`).
- `asyncio_mode = auto` — write `async def test_...` without decorators.

## Commands

```bash
uv sync --dev                                              # install deps
docker compose up -d postgres                              # database on 5432
uv run alembic upgrade head                                # migrations
uv run alembic revision --autogenerate -m "..."            # new migration
uv run uvicorn lumen.main:create_app --factory --reload    # run app

uv run ruff check .            # lint
uv run ruff format .           # format
uv run mypy src                # types (strict)
uv run lint-imports            # architecture contracts
uv run pytest                  # tests (Docker required)
uv run pytest -m "not integration"   # unit tests only, no Docker
uv run pytest --cov=src/lumen        # coverage
```

CI (`.github/workflows/ci.yml`) runs `ruff check`, `ruff format --check`, `mypy src`, `lint-imports` and `pytest`.
