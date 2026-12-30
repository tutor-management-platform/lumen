# === Build ===
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS builder

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

# Dependencies first so the layer is reused while only sources change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-install-project --no-dev

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev

# === Runtime ===
FROM python:3.13-slim-bookworm

RUN groupadd --system lumen && useradd --system --gid lumen --create-home lumen

WORKDIR /app

COPY --from=builder --chown=lumen:lumen /app/.venv /app/.venv
COPY --chown=lumen:lumen src ./src
COPY --chown=lumen:lumen migrations ./migrations
COPY --chown=lumen:lumen alembic.ini ./

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER lumen

EXPOSE 8000

CMD ["uvicorn", "lumen.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "10"]
