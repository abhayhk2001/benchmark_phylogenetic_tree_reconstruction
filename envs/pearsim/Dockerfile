# syntax=docker/dockerfile:1
# Legacy pearsim simulator (needs numpy<1.24) with pairtree lib on PYTHONPATH
# (pearsim imports pairtree's util/common) and pairtree-experiments inputs.
# LOCAL ONLY: pearsim has no licence file; do not push or redistribute.
ARG BASE=python:3.8-slim-bookworm@sha256:1d52838af602b4b5a831beb13a0e4d073280665ea7be7f69ce2382f29c5a613f
FROM ${BASE}
ARG PEARSIM_REPO
ARG PEARSIM_COMMIT
ARG PAIRTREE_REPO
ARG PAIRTREE_COMMIT
ARG PAIRTREE_EXPERIMENTS_REPO
ARG PAIRTREE_EXPERIMENTS_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
RUN git clone -q "$PEARSIM_REPO" /opt/pearsim && git -C /opt/pearsim checkout -q "$PEARSIM_COMMIT" \
    && git clone -q "$PAIRTREE_REPO" /opt/pairtree && git -C /opt/pairtree checkout -q "$PAIRTREE_COMMIT" \
    && git clone -q "$PAIRTREE_EXPERIMENTS_REPO" /opt/pairtree-experiments \
    && git -C /opt/pairtree-experiments checkout -q "$PAIRTREE_EXPERIMENTS_COMMIT" \
    && rm -rf /opt/pearsim/.git /opt/pairtree/.git /opt/pairtree-experiments/.git
# bench patch (envs/pins.json "patches"): guard the empty garbage vstack for G = 0.
COPY g0-garbage.patch /opt/pearsim-grid/g0-garbage.patch
RUN cd /opt/pearsim && git apply --verbose /opt/pearsim-grid/g0-garbage.patch
COPY pearsim_truth.py /opt/pearsim-grid/pearsim_truth.py
ENV PYTHONPATH=/opt/pearsim:/opt/pairtree/lib \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 NUMBA_NUM_THREADS=1
LABEL org.opencontainers.image.source="$PEARSIM_REPO" org.opencontainers.image.revision="$PEARSIM_COMMIT" \
      bench.tool="pearsim" bench.redistributable="false"
WORKDIR /work
