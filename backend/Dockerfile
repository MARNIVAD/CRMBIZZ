# syntax=docker/dockerfile:1

# ---- builder: resolve and install dependencies into a self-contained venv ----
FROM python:3.11-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt .
# Binary wheels only: every dependency ships one for cp311 (asyncpg does not use libpq, Pillow
# bundles its codecs), so the image needs no compiler and no -dev system packages.
RUN pip install --only-binary :all: -r requirements.txt

# ---- runtime: python-slim + the venv + the code, running as an unprivileged user ----
FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

RUN useradd --create-home --uid 10001 appuser

WORKDIR /backend
COPY --from=builder /opt/venv /opt/venv
COPY --chown=appuser:appuser . .
# QR PNGs are written here at runtime (mounted as a volume in docker-compose.yml).
RUN mkdir -p /backend/app/static/qr && chown -R appuser:appuser /backend/app/static

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
