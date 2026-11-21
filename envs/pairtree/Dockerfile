# syntax=docker/dockerfile:1
# Pairtree (+ clustervars) with projectppm compiled. Build via scripts/build_images.sh.
ARG BASE=python:3.11-slim-bookworm@sha256:a83ba18aef0f865b1a4a611c2cf460fe446f2795673bbb9fe43be570439e3b39
FROM ${BASE}
ARG PAIRTREE_REPO
ARG PAIRTREE_COMMIT
ARG PROJECTPPM_REPO
ARG PROJECTPPM_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git gcc libc6-dev make time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
RUN git clone -q "$PAIRTREE_REPO" /opt/pairtree && git -C /opt/pairtree checkout -q "$PAIRTREE_COMMIT" \
    && git clone -q "$PROJECTPPM_REPO" /opt/pairtree/lib/projectppm \
    && git -C /opt/pairtree/lib/projectppm checkout -q "$PROJECTPPM_COMMIT" \
    && cd /opt/pairtree/lib/projectppm && bash make.sh && rm -rf /opt/pairtree/.git
ENV PATH=/opt/pairtree/bin:$PATH \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
LABEL org.opencontainers.image.source="$PAIRTREE_REPO" org.opencontainers.image.revision="$PAIRTREE_COMMIT" \
      bench.tool="pairtree" bench.redistributable="true"
WORKDIR /work
