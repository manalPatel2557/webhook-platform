.PHONY: lint typecheck contracts test check

lint:
	ruff check src tests
	ruff format --check src tests

typecheck:
	mypy

contracts:
	lint-imports

test:
	pytest --cov --cov-report=term-missing

check: lint typecheck contracts test
