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
    uv run --frozen deno fmt --check
    uv run --frozen deno lint
    uv run --frozen deno check cardstock/static/*.js
    ./scripts/slop-guard.sh

fmt:
    uv run --frozen ruff format .
    uv run --frozen ruff check --fix .
    uv run --frozen deno fmt


# Snapshot a tuckbox checkout's build into inputs/tuckbox/ (default: the sibling checkout)
fetch-tuckbox repo="../tuckbox":
    just --justfile {{repo}}/justfile --working-directory {{repo}} build
    rm -rf inputs/tuckbox && mkdir -p inputs/tuckbox
    cp {{repo}}/build/*.tarotdeck inputs/tuckbox/
    test ! -f {{repo}}/build/names.json || cp {{repo}}/build/names.json inputs/tuckbox/
    git -C {{repo}} describe --always --dirty > inputs/tuckbox/SOURCE

# Render inputs/tuckbox/ into _site/
build art="../reference-decks" look="../web/look":
    uv run --frozen cardstock build --input inputs/tuckbox --art {{art}} --look {{look}} --out _site

# Build and serve on 127.0.0.1, rebuilding when the copy changes
serve port="8000" art="../reference-decks" look="../web/look":
    uv run --frozen cardstock serve --input inputs/tuckbox --art {{art}} --look {{look}} --port {{port}}
