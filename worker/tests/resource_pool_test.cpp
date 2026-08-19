#include "resource_pool.hpp"

#include <atomic>
#include <cassert>
#include <chrono>
#include <thread>

int main() {
  scheduler::ResourcePool pool(2, 1024);
  assert(pool.acquire(2, 768, std::chrono::milliseconds(10)));
  assert(pool.available_cpu_units() == 0);
  assert(pool.active_tasks() == 1);

  std::atomic<bool> second_acquired{false};
  std::thread waiting([&] {
    second_acquired = pool.acquire(1, 256, std::chrono::milliseconds(500));
    if (second_acquired) {
      pool.release(1, 256);
    }
  });

  std::this_thread::sleep_for(std::chrono::milliseconds(50));
  assert(!second_acquired);
  pool.release(2, 768);
  waiting.join();

  assert(second_acquired);
  assert(pool.available_cpu_units() == 2);
  assert(pool.available_memory_mb() == 1024);
  assert(pool.active_tasks() == 0);
  assert(!pool.acquire(3, 128, std::chrono::milliseconds(10)));
  return 0;
}
