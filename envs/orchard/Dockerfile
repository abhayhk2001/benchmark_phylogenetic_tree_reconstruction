# syntax=docker/dockerfile:1
# Orchard with projectppm compiled. Build via scripts/build_images.sh.
ARG BASE=python:3.10-slim-bookworm@sha256:5be5aaecb962a41567bc8041f1e9e3432cb085b037fe057f9a562630b2e4b370
FROM ${BASE}
ARG ORCHARD_REPO
ARG ORCHARD_COMMIT
ARG PROJECTPPM_REPO
ARG PROJECTPPM_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git gcc libc6-dev make time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
RUN git clone -q "$ORCHARD_REPO" /opt/orchard && git -C /opt/orchard checkout -q "$ORCHARD_COMMIT" \
    && git clone -q "$PROJECTPPM_REPO" /opt/orchard/lib/projectppm \
    && git -C /opt/orchard/lib/projectppm checkout -q "$PROJECTPPM_COMMIT" \
    && cd /opt/orchard/lib/projectppm && bash make.sh && rm -rf /opt/orchard/.git
ENV ORCH_DIR=/opt/orchard PATH=/opt/orchard/bin:$PATH \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
LABEL org.opencontainers.image.source="$ORCHARD_REPO" org.opencontainers.image.revision="$ORCHARD_COMMIT" \
      bench.tool="orchard" bench.redistributable="true"
WORKDIR /work
