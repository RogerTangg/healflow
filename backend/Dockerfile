# Backend: FastAPI + Playwright. The official Playwright image ships Chromium and its
# system libraries; its version must match the playwright package in uv.lock.
FROM mcr.microsoft.com/playwright/python:v1.65.2-noble

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev
# Bake the tokenizer vocabulary into the image: otherwise the first healed step
# waits ~40 s while tiktoken downloads it.
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
COPY app ./app

EXPOSE 8000
CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0", "--port", "8000"]
