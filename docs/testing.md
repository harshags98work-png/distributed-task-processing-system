# Testing Strategy

The test suite is split by failure boundary:

- API tests verify validation, persistence, list filtering, task detail, and worker health responses.
- Scheduler tests verify priority ordering and recovery from a retryable failure.
- The C++ test holds and releases leases across threads to verify blocking, capacity restoration, and oversized-request rejection.
- The gRPC integration check starts the real C++ binary and calls it through the generated asynchronous Python client. It covers health, success, structured failure, and concurrent requests.
- The container job validates the Compose model and builds both application images.

GitHub Actions runs these checks independently so a language build or cross-service contract failure is visible without hiding the other results.
