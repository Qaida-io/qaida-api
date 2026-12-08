# Образ удаленного режима qaida-mcp (черновик, не собирался на сервере).
# Сборка из папки mcp/ репозитория, версии зависимостей — из uv.lock:
#   docker build -f deploy/Dockerfile -t qaida-mcp:<версия> .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.11.6 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY src ./src
RUN uv sync --locked --no-dev --no-editable && rm -rf /root/.cache

ENV PATH=/app/.venv/bin:$PATH
USER 65534:65534
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=2)"]

# Ключ пользователя приходит в каждом запросе; QAIDA_API_KEY в образ и в окружение не передавать.
ENTRYPOINT ["qaida-mcp", "--http", "--host", "0.0.0.0", "--port", "8000"]
