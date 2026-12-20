default:
    @just --list

check: lint test

test *args:
    uv run --frozen pytest {{args}}

lint:
    uv run --frozen ruff format --check .
    uv run --frozen ruff check .
    uv run --frozen ty check
    uv run --frozen lint-imports --no-cache
    ./scripts/slop-guard.sh

fmt:
    uv run --frozen ruff format .
    uv run --frozen ruff check --fix .


# Snapshot a tuckbox checkout's build into inputs/tuckbox/ (default: the sibling checkout)
fetch-tuckbox repo="../tuckbox":
    just --justfile {{repo}}/justfile --working-directory {{repo}} build
    rm -rf inputs/tuckbox && mkdir -p inputs/tuckbox
    cp {{repo}}/build/*.tarotdeck inputs/tuckbox/
    test ! -f {{repo}}/build/names.json || cp {{repo}}/build/names.json inputs/tuckbox/
    git -C {{repo}} describe --always --dirty > inputs/tuckbox/SOURCE
