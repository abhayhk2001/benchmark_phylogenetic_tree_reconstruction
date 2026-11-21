# syntax=docker/dockerfile:1
# Data-inspection environment: R (fst, data.table, jsonlite; CRAN snapshot fixed by the
# rocker/r-ver 4.4.2 image) and Python (pandas, pyarrow; pinned in lock/requirements.txt).
ARG BASE=rocker/r-ver:4.4.2@sha256:df26749182af64d5263bf64149d51a427b476ed28c4e046997143be3f97fdd7c
FROM ${BASE}
ARG PYTHON_PREFIX=/opt/py
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-venv time \
    && rm -rf /var/lib/apt/lists/*
RUN install2.r --error --skipinstalled fst data.table jsonlite
RUN python3 -m venv /opt/py
COPY lock/requirements.txt /opt/lock/requirements.txt
RUN /opt/py/bin/pip install --no-cache-dir --no-deps -r /opt/lock/requirements.txt
ENV PATH=/opt/py/bin:$PATH OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
LABEL bench.tool="inspect" bench.redistributable="true"
WORKDIR /work
