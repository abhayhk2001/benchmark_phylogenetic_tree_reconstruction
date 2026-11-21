# syntax=docker/dockerfile:1
# CONIPHER: bioconda `conipher` environment (R 4.1.3 + PyClone 0.13.1 + R deps), with the
# CONIPHER R package then reinstalled from the commit pinned in envs/pins.json.
# The conda solve is fixed by lock/conda-explicit.txt once it exists (see scripts/lock_conda.sh).
ARG BASE=mambaorg/micromamba:1.5.10-bookworm-slim@sha256:e3797091302382ea841498bc93a7b0a50f7c1448333d5e946d2d1608d0c5f43d
FROM ${BASE}
ARG CONIPHER_REPO
ARG CONIPHER_COMMIT
USER root
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git time \
    && rm -rf /var/lib/apt/lists/*
COPY lock/conda-explicit.txt /opt/lock/conda-explicit.txt
RUN micromamba create -y -n conipher -f /opt/lock/conda-explicit.txt && micromamba clean -a -y
RUN git clone -q "$CONIPHER_REPO" /opt/CONIPHER && git -C /opt/CONIPHER checkout -q "$CONIPHER_COMMIT" \
    && micromamba run -n conipher R CMD INSTALL /opt/CONIPHER && rm -rf /opt/CONIPHER/.git
ENV PATH=/opt/conda/envs/conipher/bin:$PATH \
    OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
LABEL org.opencontainers.image.source="$CONIPHER_REPO" org.opencontainers.image.revision="$CONIPHER_COMMIT" \
      bench.tool="conipher" bench.redistributable="true"
WORKDIR /work
