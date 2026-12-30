FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.14 /uv /usr/local/bin/uv
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
WORKDIR /app

COPY pyproject.toml uv.lock ./
# Compiled files make starting much faster, above all on a small processor.
RUN uv sync --frozen --no-dev --no-cache --compile-bytecode

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY mcp_server ./mcp_server
RUN python -m compileall -q app mcp_server alembic

RUN useradd --system --uid 10001 app
USER app

EXPOSE 8000
CMD ["uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--no-proxy-headers"]
