format:
	uv run ruff format

lint:
	uv run ruff check --fix

# tests/snapshot holds local-only snapshot tests (not in the repo), so skip them
test:
	uv run pytest --ignore=tests/snapshot

# Run the tests with a coverage report, listing uncovered lines
coverage:
	uv run pytest --ignore=tests/snapshot --cov=ipccar5 --cov-report=term-missing

validate: format lint test
