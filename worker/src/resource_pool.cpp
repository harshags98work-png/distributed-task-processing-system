#include "resource_pool.hpp"

#include <algorithm>

namespace scheduler {

ResourcePool::ResourcePool(std::uint32_t total_cpu_units, std::uint64_t total_memory_mb)
    : total_cpu_units_(std::max<std::uint32_t>(1, total_cpu_units)),
      total_memory_mb_(std::max<std::uint64_t>(1, total_memory_mb)),
      available_cpu_units_(total_cpu_units_),
      available_memory_mb_(total_memory_mb_) {}

bool ResourcePool::acquire(std::uint32_t cpu_units, std::uint64_t memory_mb,
                           std::chrono::milliseconds timeout,
                           const std::function<bool()>& cancelled) {
  if (cpu_units == 0 || memory_mb == 0 || cpu_units > total_cpu_units_ ||
      memory_mb > total_memory_mb_) {
    return false;
  }

  const auto deadline = std::chrono::steady_clock::now() + timeout;
  std::unique_lock<std::mutex> lock(mutex_);
  while (available_cpu_units_ < cpu_units || available_memory_mb_ < memory_mb) {
    if (cancelled()) {
      return false;
    }
    if (resources_changed_.wait_until(lock, deadline) == std::cv_status::timeout) {
      return false;
    }
  }
  available_cpu_units_ -= cpu_units;
  available_memory_mb_ -= memory_mb;
  ++active_tasks_;
  return true;
}

void ResourcePool::release(std::uint32_t cpu_units, std::uint64_t memory_mb) {
  {
    std::lock_guard<std::mutex> lock(mutex_);
    available_cpu_units_ = std::min(total_cpu_units_, available_cpu_units_ + cpu_units);
    available_memory_mb_ = std::min(total_memory_mb_, available_memory_mb_ + memory_mb);
    if (active_tasks_ > 0) {
      --active_tasks_;
    }
  }
  resources_changed_.notify_all();
}

std::uint32_t ResourcePool::total_cpu_units() const { return total_cpu_units_; }

std::uint64_t ResourcePool::total_memory_mb() const { return total_memory_mb_; }

std::uint32_t ResourcePool::available_cpu_units() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return available_cpu_units_;
}

std::uint64_t ResourcePool::available_memory_mb() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return available_memory_mb_;
}

std::uint32_t ResourcePool::active_tasks() const {
  std::lock_guard<std::mutex> lock(mutex_);
  return active_tasks_;
}

ResourceLease::ResourceLease(ResourcePool& pool, std::uint32_t cpu_units,
                             std::uint64_t memory_mb)
    : pool_(pool), cpu_units_(cpu_units), memory_mb_(memory_mb) {}

ResourceLease::~ResourceLease() { pool_.release(cpu_units_, memory_mb_); }

}  // namespace scheduler
