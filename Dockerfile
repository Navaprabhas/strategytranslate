# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System deps kept minimal; matplotlib + pandas wheels are self-contained.
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies first for better layer caching.
# Core runtime + optional extras (mcp + google-adk) so the image bundles both
# the FastAPI app and the standalone MCP server.
COPY requirements.txt requirements-adk.txt ./
RUN pip install --upgrade pip \
    && pip install -r requirements.txt -r requirements-adk.txt

# Copy application code.
COPY pyproject.toml ./
COPY strategytranslate ./strategytranslate

RUN pip install --no-deps -e .

# Cloud Run injects $PORT; default to 8000 locally.
ENV API_HOST=0.0.0.0 \
    API_PORT=8000 \
    PORT=8000 \
    ALLOW_SYNTHETIC_DATA=true

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD curl -fsS "http://localhost:${PORT}/health" || exit 1

# Honour Cloud Run's $PORT at runtime.
CMD ["sh", "-c", "uvicorn strategytranslate.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
