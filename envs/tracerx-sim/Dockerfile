# syntax=docker/dockerfile:1
# TRACERx simulation tool, run through the seeded wrapper envs/tracerx-sim/simulate_seeded.py
# (converted from scripts/make_tx_simulations.ipynb, sections 1-2), and the clean D1-grid
# wrapper envs/tracerx-sim/simulate_grid.py (one seeded tumour per grid slot).
ARG BASE=python:3.9-slim-bookworm@sha256:a02e9c5406c416c504d6c9a1a306ff4080c3173f1008d192f953bd20382a2d5c
FROM ${BASE}
ARG TRACERX_SIMULATION_TOOL_REPO
ARG TRACERX_SIMULATION_TOOL_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git graphviz time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
RUN git clone -q "$TRACERX_SIMULATION_TOOL_REPO" /opt/tracerx-sim \
    && git -C /opt/tracerx-sim checkout -q "$TRACERX_SIMULATION_TOOL_COMMIT" && rm -rf /opt/tracerx-sim/.git
# bench patch (envs/pins.json "patches"): one REF/ALT pair per mutation across samples.
COPY alleles-per-position.patch /opt/tracerx-sim/bench/alleles-per-position.patch
RUN cd /opt/tracerx-sim && git apply --verbose bench/alleles-per-position.patch
COPY simulate_seeded.py /opt/tracerx-sim/scripts/simulate_seeded.py
COPY simulate_grid.py /opt/tracerx-sim/scripts/simulate_grid.py
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
LABEL org.opencontainers.image.source="$TRACERX_SIMULATION_TOOL_REPO" \
      org.opencontainers.image.revision="$TRACERX_SIMULATION_TOOL_COMMIT" \
      bench.tool="tracerx-sim" bench.redistributable="true"
WORKDIR /work
