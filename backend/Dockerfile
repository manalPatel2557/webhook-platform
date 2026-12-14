# One image for the api, worker, migrate and partitions services (design C.7.3).
# Multi-stage: the build stage installs the package; the runtime stage holds only what runs.
FROM python:3.12-slim AS build
WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install .

FROM python:3.12-slim
# no .pyc writes and unbuffered logs: the container filesystem is read-only (Compose)
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
# base-image OS packages lag Debian security fixes; Trivy fails CI on fixable HIGH/CRITICAL (NFR-SEC-02)
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
COPY --from=build /install /usr/local
WORKDIR /app
COPY alembic.ini ./
COPY migrations ./migrations
COPY config ./config
USER 10001:10001
EXPOSE 8000
# JSON logs; uvicorn's access log is off: the API writes its own line without query strings
CMD ["uvicorn", "webhooks.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", \
     "--log-config", "config/logging.json"]
