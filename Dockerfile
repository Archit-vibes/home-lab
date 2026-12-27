# CPU only. Image tags are pinned; Python packages come from requirements-speech.lock, web packages from
# web/package-lock.json.
FROM node:22.24.0-trixie-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json web/.npmrc ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:3.13.18-slim-trixie AS deps
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
COPY requirements-speech.lock ./
# torch first, from the CPU index only, so the PyPI build with NVIDIA packages is never chosen. --no-deps: the lock
# already lists everything, and resemblyzer would otherwise ask for the source-only `webrtcvad`.
RUN /venv/bin/pip install --no-deps --index-url https://download.pytorch.org/whl/cpu \
        "$(grep -m1 '^torch==' requirements-speech.lock)" \
    && /venv/bin/pip install --no-deps -r requirements-speech.lock

FROM python:3.13.18-slim-trixie
ENV PATH=/venv/bin:$PATH \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    JARVIS_DATA_DIR=/data \
    ORT_DISABLE_TELEMETRY=1 \
    NUMBA_CACHE_DIR=/tmp/numba
# NUMBA_CACHE_DIR: librosa (used by resemblyzer) fails to import its audio code when numba has nowhere to write.
RUN useradd --system --uid 10001 --no-create-home jarvis \
    && install -d -o jarvis -g jarvis /data /models
WORKDIR /app
COPY --from=deps /venv /venv
COPY core/ core/
COPY config/ config/
COPY skills/ skills/
COPY personalities/ personalities/
COPY integrations/ integrations/
COPY --from=web /web/dist web/dist
ARG JARVIS_VERSION=dev
ENV JARVIS_VERSION=$JARVIS_VERSION
USER jarvis
EXPOSE 8000
# Ping timeout: a pong waits behind what is queued, up to about 1.2 MB of spoken reply. Measured: at 10 kB/s the
# default of 20 s lost the third sentence; 120 s delivers all at 20 kB/s, and at 10 kB/s is still just too short.
CMD ["uvicorn", "core.main:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--http", "core.main:Connections", "--ws-max-size", "1048576", "--ws-ping-timeout", "120", "--no-proxy-headers", "--no-access-log"]
