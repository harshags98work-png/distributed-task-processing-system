#pragma once

#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <mutex>

namespace scheduler {

class ResourcePool {
 public:
  ResourcePool(std::uint32_t total_cpu_units, std::uint64_t total_memory_mb);

  bool acquire(std::uint32_t cpu_units, std::uint64_t memory_mb,
               std::chrono::milliseconds timeout,
               const std::function<bool()>& cancelled = [] { return false; });
  void release(std::uint32_t cpu_units, std::uint64_t memory_mb);

  std::uint32_t total_cpu_units() const;
  std::uint64_t total_memory_mb() const;
  std::uint32_t available_cpu_units() const;
  std::uint64_t available_memory_mb() const;
  std::uint32_t active_tasks() const;

 private:
  const std::uint32_t total_cpu_units_;
  const std::uint64_t total_memory_mb_;
  std::uint32_t available_cpu_units_;
  std::uint64_t available_memory_mb_;
  std::uint32_t active_tasks_{0};
  mutable std::mutex mutex_;
  std::condition_variable resources_changed_;
};

class ResourceLease {
 public:
  ResourceLease(ResourcePool& pool, std::uint32_t cpu_units, std::uint64_t memory_mb);
  ~ResourceLease();

  ResourceLease(const ResourceLease&) = delete;
  ResourceLease& operator=(const ResourceLease&) = delete;

 private:
  ResourcePool& pool_;
  std::uint32_t cpu_units_;
  std::uint64_t memory_mb_;
};

}  // namespace scheduler
