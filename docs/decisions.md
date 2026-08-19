# Design Decisions

## Separate orchestration from execution

Python provides a concise API and persistence layer, while C++ makes resource ownership and concurrent execution explicit. gRPC provides a typed boundary rather than sharing implementation details.

## Resource leases instead of task-count limits

Two tasks can have very different requirements. Admission checks both CPU units and memory, which demonstrates scheduling pressure more accurately than a single maximum-concurrency value.

## Controlled task handlers

The worker supports `echo`, `sum`, `sleep`, and injected `fail` handlers. Avoiding arbitrary command execution keeps the public API safe to run locally and makes expected behavior testable.

## Attempt history instead of overwriting failures

A task row represents current state; attempt rows preserve how it reached that state. This makes retry behavior observable and gives result aggregation a stable foundation.

## Explicit limits

Task payload size, requested resources, timeouts, and retry counts are validated at the API boundary. The worker independently rejects requests that exceed its configured capacity.
