.PHONY: install generate test lint cpp-build cpp-test integration demo down logs

install:
	python -m pip install -e '.[dev,proto]'

generate:
	./scripts/generate_python_proto.sh

test:
	pytest --cov=task_orchestrator --cov-report=term-missing

lint:
	ruff check .

cpp-build:
	cmake -S worker -B build/worker
	cmake --build build/worker --parallel

cpp-test: cpp-build
	ctest --test-dir build/worker --output-on-failure

integration:
	python integration/worker_rpc_check.py

demo:
	docker compose up --build

down:
	docker compose down

logs:
	docker compose logs -f orchestrator worker
