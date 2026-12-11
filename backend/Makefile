.PHONY: lint typecheck contracts test check

lint:
	ruff check src tests migrations
	ruff format --check src tests migrations

typecheck:
	mypy

contracts:
	lint-imports

test:
	pytest --cov --cov-report=term-missing

check: lint typecheck contracts test
