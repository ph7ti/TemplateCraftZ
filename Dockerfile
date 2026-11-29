FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Non-root user for container hardening
RUN groupadd --system appgroup && useradd --system --gid appgroup --home /app appuser

COPY requirements.txt requirements-enterprise.txt ./
RUN pip install --upgrade pip && pip install -r requirements-enterprise.txt

COPY manage.py pytest.ini ./
COPY config/ ./config/
COPY core/ ./core/
COPY studio/ ./studio/
COPY frontend/ ./frontend/
COPY backend/ ./backend/

RUN python manage.py collectstatic --noinput && chown -R appuser:appgroup /app

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')" || exit 1

CMD ["sh", "-c", "python manage.py migrate --noinput && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --timeout 60"]
