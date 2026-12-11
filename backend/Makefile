.PHONY: lint typecheck contracts test check openapi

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

# Regenerate the committed API contract after changing a route (C.8.1)
openapi:
	python -c "import json; from webhooks.api.main import app; print(json.dumps(app.openapi(), indent=2))" > openapi.json
