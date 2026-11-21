# syntax=docker/dockerfile:1
# pyclone-vi installed from the commit tarball pinned in lock/requirements.txt. Build via scripts/build_images.sh.
ARG BASE=python:3.12-slim-bookworm@sha256:935c3c5b12357a7e10caa9c1e6ca5692344d97cf229832ef584be2cec9fc03df
FROM ${BASE}
ARG PYCLONE_VI_REPO
ARG PYCLONE_VI_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
LABEL org.opencontainers.image.source="$PYCLONE_VI_REPO" org.opencontainers.image.revision="$PYCLONE_VI_COMMIT" \
      bench.tool="pyclone-vi" bench.redistributable="true"
WORKDIR /work
