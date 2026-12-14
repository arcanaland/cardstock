default:
    @just --list

check: lint test

test *args:
    uv run --frozen pytest {{args}}

lint:
    uv run --frozen ruff format --check .
    uv run --frozen ruff check .
    uv run --frozen ty check
    ./scripts/slop-guard.sh

fmt:
    uv run --frozen ruff format .
    uv run --frozen ruff check --fix .

