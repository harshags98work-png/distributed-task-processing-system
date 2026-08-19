cmake_minimum_required(VERSION 3.20)
project(distributed_task_worker LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(Protobuf REQUIRED)
find_package(gRPC CONFIG REQUIRED)
find_package(Threads REQUIRED)
find_program(GRPC_CPP_PLUGIN grpc_cpp_plugin REQUIRED)

set(PROTO_FILE "${CMAKE_CURRENT_SOURCE_DIR}/../proto/task_service.proto")
set(PROTO_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../proto")
set(GENERATED_DIR "${CMAKE_CURRENT_BINARY_DIR}/generated")
file(MAKE_DIRECTORY "${GENERATED_DIR}")

set(PROTO_SOURCES
    "${GENERATED_DIR}/task_service.pb.cc"
    "${GENERATED_DIR}/task_service.grpc.pb.cc")
set(PROTO_HEADERS
    "${GENERATED_DIR}/task_service.pb.h"
    "${GENERATED_DIR}/task_service.grpc.pb.h")

add_custom_command(
    OUTPUT ${PROTO_SOURCES} ${PROTO_HEADERS}
    COMMAND ${Protobuf_PROTOC_EXECUTABLE}
    ARGS --proto_path=${PROTO_DIR}
         --cpp_out=${GENERATED_DIR}
         --grpc_out=${GENERATED_DIR}
         --plugin=protoc-gen-grpc=${GRPC_CPP_PLUGIN}
         ${PROTO_FILE}
    DEPENDS ${PROTO_FILE}
    VERBATIM)

add_library(task_proto ${PROTO_SOURCES} ${PROTO_HEADERS})
target_include_directories(task_proto PUBLIC ${GENERATED_DIR})
target_link_libraries(task_proto PUBLIC protobuf::libprotobuf gRPC::grpc++)

add_library(resource_pool src/resource_pool.cpp)
target_include_directories(resource_pool PUBLIC include)
target_link_libraries(resource_pool PUBLIC Threads::Threads)
target_compile_options(resource_pool PRIVATE -Wall -Wextra -Wpedantic)

add_executable(task_worker src/main.cpp)
target_include_directories(task_worker PRIVATE include ${GENERATED_DIR})
target_link_libraries(task_worker PRIVATE resource_pool task_proto gRPC::grpc++_reflection)
target_compile_options(task_worker PRIVATE -Wall -Wextra -Wpedantic)

enable_testing()
add_executable(resource_pool_test tests/resource_pool_test.cpp)
target_link_libraries(resource_pool_test PRIVATE resource_pool Threads::Threads)
add_test(NAME resource_pool_test COMMAND resource_pool_test)
