#!/usr/bin/env sh
set -eu

python -m grpc_tools.protoc \
  -I proto \
  --python_out=src/task_orchestrator/generated \
  --grpc_python_out=src/task_orchestrator/generated \
  proto/task_service.proto

# grpcio-tools generates an absolute sibling import. Package builds need a relative import.
sed -i.bak 's/^import task_service_pb2 as task__service__pb2/from . import task_service_pb2 as task__service__pb2/' \
  src/task_orchestrator/generated/task_service_pb2_grpc.py
rm src/task_orchestrator/generated/task_service_pb2_grpc.py.bak
