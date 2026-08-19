#include <grpcpp/grpcpp.h>

#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <mutex>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <unordered_map>

#include "resource_pool.hpp"
#include "task_service.grpc.pb.h"

namespace {

std::string environment(const char* name, const std::string& fallback) {
  const char* value = std::getenv(name);
  return value == nullptr ? fallback : value;
}

std::uint64_t environment_number(const char* name, std::uint64_t fallback) {
  try {
    return std::stoull(environment(name, std::to_string(fallback)));
  } catch (const std::exception&) {
    return fallback;
  }
}

class WorkerService final : public scheduler::v1::WorkerService::Service {
 public:
  WorkerService(std::string worker_id, std::uint32_t cpu_units, std::uint64_t memory_mb,
                std::chrono::seconds resource_wait)
      : worker_id_(std::move(worker_id)),
        resources_(cpu_units, memory_mb),
        resource_wait_(resource_wait) {}

  grpc::Status ExecuteTask(grpc::ServerContext* context,
                           const scheduler::v1::TaskRequest* request,
                           scheduler::v1::TaskResult* response) override {
    response->set_task_id(request->task_id());
    response->set_attempt_id(request->attempt_id());
    response->set_worker_id(worker_id_);
    set_status(request->attempt_id(), scheduler::v1::EXECUTION_STATUS_WAITING_FOR_RESOURCES);

    const auto cpu_units = request->resources().cpu_units();
    const auto memory_mb = request->resources().memory_mb();
    const bool acquired = resources_.acquire(
        cpu_units, memory_mb, resource_wait_, [context] { return context->IsCancelled(); });
    if (!acquired) {
      const bool impossible = cpu_units > resources_.total_cpu_units() ||
                              memory_mb > resources_.total_memory_mb();
      set_failure(response, impossible ? "REQUEST_EXCEEDS_CAPACITY" : "RESOURCE_WAIT_TIMEOUT",
                  impossible ? "Requested resources exceed worker capacity"
                             : "Resources were not available before the wait timeout",
                  !impossible);
      set_status(request->attempt_id(), scheduler::v1::EXECUTION_STATUS_FAILED);
      return grpc::Status::OK;
    }

    scheduler::ResourceLease lease(resources_, cpu_units, memory_mb);
    set_status(request->attempt_id(), scheduler::v1::EXECUTION_STATUS_RUNNING);
    const auto started = std::chrono::steady_clock::now();

    try {
      if (context->IsCancelled()) {
        response->set_status(scheduler::v1::EXECUTION_STATUS_CANCELLED);
      } else if (request->task_type() == "echo") {
        response->set_output(request->payload());
        response->set_status(scheduler::v1::EXECUTION_STATUS_SUCCEEDED);
      } else if (request->task_type() == "sum") {
        response->set_output(std::to_string(sum_values(request->payload())));
        response->set_status(scheduler::v1::EXECUTION_STATUS_SUCCEEDED);
      } else if (request->task_type() == "sleep") {
        execute_sleep(context, request->payload(), response);
      } else if (request->task_type() == "fail") {
        set_failure(response, "INJECTED_FAILURE", "Failure requested by the test task", true);
      } else {
        set_failure(response, "UNKNOWN_TASK_TYPE", "The worker does not support this task type",
                    false);
      }
    } catch (const std::exception& error) {
      set_failure(response, "INVALID_PAYLOAD", error.what(), false);
    }

    const auto duration = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - started);
    response->set_duration_ms(duration.count());
    set_status(request->attempt_id(), response->status());
    return grpc::Status::OK;
  }

  grpc::Status GetTaskStatus(grpc::ServerContext*,
                             const scheduler::v1::TaskStatusRequest* request,
                             scheduler::v1::TaskStatusResponse* response) override {
    response->set_attempt_id(request->attempt_id());
    response->set_worker_id(worker_id_);
    std::lock_guard<std::mutex> lock(status_mutex_);
    const auto item = attempt_status_.find(request->attempt_id());
    response->set_status(item == attempt_status_.end()
                             ? scheduler::v1::EXECUTION_STATUS_UNSPECIFIED
                             : item->second);
    return grpc::Status::OK;
  }

  grpc::Status Health(grpc::ServerContext*, const scheduler::v1::HealthRequest*,
                      scheduler::v1::HealthResponse* response) override {
    response->set_worker_id(worker_id_);
    response->set_status("ready");
    response->set_total_cpu_units(resources_.total_cpu_units());
    response->set_available_cpu_units(resources_.available_cpu_units());
    response->set_total_memory_mb(resources_.total_memory_mb());
    response->set_available_memory_mb(resources_.available_memory_mb());
    response->set_active_tasks(resources_.active_tasks());
    return grpc::Status::OK;
  }

 private:
  static std::int64_t sum_values(const std::string& payload) {
    if (payload.empty()) {
      throw std::invalid_argument("sum expects comma-separated integers");
    }
    std::stringstream stream(payload);
    std::string token;
    std::int64_t total = 0;
    while (std::getline(stream, token, ',')) {
      std::size_t parsed = 0;
      const auto value = std::stoll(token, &parsed);
      if (parsed != token.size()) {
        throw std::invalid_argument("sum payload contains a non-integer value");
      }
      total += value;
    }
    return total;
  }

  static void execute_sleep(grpc::ServerContext* context, const std::string& payload,
                            scheduler::v1::TaskResult* response) {
    const auto milliseconds = std::stoll(payload);
    if (milliseconds < 0 || milliseconds > 10'000) {
      throw std::invalid_argument("sleep expects milliseconds between 0 and 10000");
    }
    const auto deadline = std::chrono::steady_clock::now() +
                          std::chrono::milliseconds(milliseconds);
    while (std::chrono::steady_clock::now() < deadline) {
      if (context->IsCancelled()) {
        response->set_status(scheduler::v1::EXECUTION_STATUS_CANCELLED);
        return;
      }
      std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    response->set_output("slept:" + std::to_string(milliseconds));
    response->set_status(scheduler::v1::EXECUTION_STATUS_SUCCEEDED);
  }

  static void set_failure(scheduler::v1::TaskResult* response, const std::string& code,
                          const std::string& message, bool retryable) {
    response->set_status(scheduler::v1::EXECUTION_STATUS_FAILED);
    auto* failure = response->mutable_failure();
    failure->set_code(code);
    failure->set_message(message);
    failure->set_retryable(retryable);
  }

  void set_status(const std::string& attempt_id, scheduler::v1::ExecutionStatus status) {
    std::lock_guard<std::mutex> lock(status_mutex_);
    attempt_status_[attempt_id] = status;
  }

  std::string worker_id_;
  scheduler::ResourcePool resources_;
  std::chrono::seconds resource_wait_;
  std::mutex status_mutex_;
  std::unordered_map<std::string, scheduler::v1::ExecutionStatus> attempt_status_;
};

}  // namespace

int main() {
  const auto worker_id = environment("WORKER_ID", "worker-local-1");
  const auto listen_address = environment("WORKER_LISTEN_ADDRESS", "0.0.0.0:50051");
  const auto cpu_units = static_cast<std::uint32_t>(environment_number("WORKER_CPU_UNITS", 4));
  const auto memory_mb = environment_number("WORKER_MEMORY_MB", 2048);
  const auto wait_seconds = environment_number("WORKER_RESOURCE_WAIT_SECONDS", 10);

  WorkerService service(worker_id, cpu_units, memory_mb,
                        std::chrono::seconds(wait_seconds));
  grpc::ServerBuilder builder;
  builder.AddListeningPort(listen_address, grpc::InsecureServerCredentials());
  builder.RegisterService(&service);
  std::unique_ptr<grpc::Server> server(builder.BuildAndStart());
  if (!server) {
    std::cerr << "Failed to start worker on " << listen_address << std::endl;
    return 1;
  }
  std::cout << "Worker " << worker_id << " listening on " << listen_address << " with "
            << cpu_units << " CPU units and " << memory_mb << " MB" << std::endl;
  server->Wait();
  return 0;
}
