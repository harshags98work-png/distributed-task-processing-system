# Contributing

This repository is a personal systems project, but focused issues and pull requests are welcome.

1. Create a branch from `main`.
2. Keep the protobuf contract backward compatible unless the change documents a version transition.
3. Run `ruff check .`, `pytest`, and the C++ tests before opening a pull request.
4. Add tests for scheduling, retry, or resource-accounting changes.
5. Explain behavior changes and operational tradeoffs in the pull request.
