# Task Lifecycle

| Task state | Meaning | Next state |
|---|---|---|
| `queued` | Eligible when `available_at` is reached | `dispatching` |
| `dispatching` | Claimed by the scheduler | `running` |
| `running` | An attempt has been sent to the worker | `succeeded`, `failed`, or `queued` |
| `succeeded` | Terminal result stored | none |
| `failed` | Terminal error stored | none |

Each execution attempt has its own `running`, `succeeded`, or `failed` status. Attempt records keep the worker ID, start and finish timestamps, result, or structured error summary.

Retryable failures are rescheduled while `attempts_made <= max_retries`. With two retries configured, a task can run at most three times: the initial attempt plus two retries. Backoff is calculated as `base_delay * 2^(attempt_number - 1)`.

Priority affects only selection from eligible queued tasks. It does not interrupt a running task.
