# Database Design

## `tasks`

Stores the submitted task, priority, requested resources, retry policy, current status, final result or error, and scheduling timestamps. The `(status, available_at, priority)` index supports the queue-selection query.

## `task_attempts`

Stores one row per dispatch, linked to `tasks` by a cascading foreign key. Attempts preserve execution number, worker ID, state, timestamps, result, and error. The `(task_id, attempt_number)` index supports chronological history lookup.

The application creates tables on startup to keep the demonstration easy to run. A production deployment should replace startup schema creation with versioned migrations and add a unique constraint for each task and attempt number.
