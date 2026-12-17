# One image for the api, worker, migrate and partitions services (design C.7.3, ADR-0018).
# Multi-stage: build stage installs on Debian 13; runtime stage is distroless non-root (NFR-SEC-10).
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /build
RUN apt-get update && apt-get upgrade -y --no-install-recommends && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml requirements.lock ./
COPY src ./src
RUN pip install --no-cache-dir --prefix=/install --require-hashes --no-deps -r requirements.lock \
  && pip install --no-cache-dir --prefix=/install --no-deps . \
  && mkdir -p /runtime-libs \
  && cp -aL /lib/*-linux-gnu/libz.so.1* /lib/*-linux-gnu/libbz2.so.1.0* \
     /lib/*-linux-gnu/liblzma.so.5* /lib/*-linux-gnu/libuuid.so.1* \
     /usr/lib/*-linux-gnu/libssl.so.3* /usr/lib/*-linux-gnu/libcrypto.so.3* \
     /usr/lib/*-linux-gnu/libffi.so.8* /usr/lib/*-linux-gnu/libsqlite3.so.0* /runtime-libs/

FROM gcr.io/distroless/cc-debian13:nonroot@sha256:147226966a55b5d45e282d5c504872f2b0abcc2ef2a3a7eba44f8e175f872bdd
# no .pyc writes and unbuffered logs: the container filesystem is read-only (Compose)
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/usr/local/bin:/usr/bin:/bin" \
    LD_LIBRARY_PATH="/usr/local/lib:/runtime-libs" \
    PYTHONPATH="/usr/local/lib/python3.12/site-packages"
COPY --from=build /runtime-libs /runtime-libs
COPY --from=build /usr/local/bin/python3.12 /usr/local/bin/python3.12
COPY --from=build /usr/local/bin/python3 /usr/local/bin/python3
COPY --from=build /usr/local/bin/python /usr/local/bin/python
COPY --from=build /usr/local/lib/libpython3.12.so* /usr/local/lib/
COPY --from=build /usr/local/lib/python3.12 /usr/local/lib/python3.12
COPY --from=build /install /usr/local
WORKDIR /app
COPY alembic.ini ./
COPY migrations ./migrations
COPY config ./config
USER 65532:65532
EXPOSE 8000
# JSON logs; uvicorn's access log is off: the API writes its own line without query strings
CMD ["uvicorn", "webhooks.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", \
     "--log-config", "config/logging.json"]
