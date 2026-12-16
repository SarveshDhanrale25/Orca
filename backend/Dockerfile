# ORCA backend. Build from the repo root:  docker compose build
# Python 3.12 is pinned on purpose: all of our scientific packages have ready-made wheels for it.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only needed by the refresh job (downloads Copernicus data). Build with --build-arg WITH_DATA=1
ARG WITH_DATA=0
RUN if [ "$WITH_DATA" = "1" ]; then pip install --no-cache-dir "copernicusmarine>=2.5"; fi

COPY backend/app ./app
COPY contracts /app/contracts
COPY scripts /app/scripts
# data/ is NOT copied: it is mounted at run time (see docker-compose.yml) so fixtures and cache stay on your disk.

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
