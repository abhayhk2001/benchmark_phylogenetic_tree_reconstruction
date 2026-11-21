# syntax=docker/dockerfile:1
# fastBE built from source (with pinned submodules) in a builder stage.
# LOCAL ONLY: the repository states no licence; do not push or redistribute.
ARG BASE=debian:bookworm-slim@sha256:734a72b3d6142a71993b4bc580ca01d8ca687f77a2c422d96a961d3376b179bc
FROM ${BASE} AS build
ARG FASTBE_REPO
ARG FASTBE_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates git cmake make g++ \
    && rm -rf /var/lib/apt/lists/*
RUN git clone -q "$FASTBE_REPO" /src/fastbe && git -C /src/fastbe checkout -q "$FASTBE_COMMIT" \
    && git -C /src/fastbe submodule update -q --init --recursive \
    && git -C /src/fastbe submodule status > /src/submodules.txt \
    && cmake -S /src/fastbe -B /src/build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build /src/build -j"$(nproc)" --target fastbe

FROM ${BASE}
ARG FASTBE_REPO
ARG FASTBE_COMMIT
RUN apt-get update && apt-get install -y --no-install-recommends time \
    && rm -rf /var/lib/apt/lists/*
COPY --from=build /src/build/src/fastbe /usr/local/bin/fastbe
COPY --from=build /src/submodules.txt /opt/lock/fastbe-submodules.txt
ENV OMP_NUM_THREADS=1
LABEL org.opencontainers.image.source="$FASTBE_REPO" org.opencontainers.image.revision="$FASTBE_COMMIT" \
      bench.tool="fastbe" bench.redistributable="false"
WORKDIR /work
