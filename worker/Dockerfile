FROM debian:bookworm-slim AS build

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       cmake \
       g++ \
       libgrpc++-dev \
       libprotobuf-dev \
       make \
       protobuf-compiler \
       protobuf-compiler-grpc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /src
COPY proto ./proto
COPY worker ./worker
RUN cmake -S worker -B build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build --parallel \
    && ctest --test-dir build --output-on-failure

FROM debian:bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends libgrpc++1.51 libprotobuf32 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 worker

COPY --from=build /src/build/task_worker /usr/local/bin/task_worker
USER worker
EXPOSE 50051
ENTRYPOINT ["/usr/local/bin/task_worker"]
