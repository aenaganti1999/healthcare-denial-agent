# Developer entry points. `make check` needs no Docker, database, network or LLM provider.
# Uses the existing uv-managed .venv without syncing it (run `uv sync` yourself to install).

.DEFAULT_GOAL := help
.PHONY: help check lint format-check typecheck test fmt

RUN ?= uv run --no-sync
PY_PATHS := src tests migrations

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-14s %s\n", $$1, $$2}'

check: lint format-check typecheck test ## Lint, format check, mypy --strict and unit tests (CI gate)

lint: ## Ruff lint
	$(RUN) ruff check $(PY_PATHS)

format-check: ## Fail if any file needs reformatting
	$(RUN) ruff format --check $(PY_PATHS)

typecheck: ## mypy --strict on src/ (configured in pyproject.toml)
	$(RUN) mypy

test: ## Unit tests (no external services)
	$(RUN) pytest -m unit

fmt: ## Apply ruff formatting and safe lint fixes
	$(RUN) ruff format $(PY_PATHS)
	$(RUN) ruff check --fix $(PY_PATHS)
