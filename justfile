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
    cp -r {{repo}}/build/records {{repo}}/build/names.json inputs/tuckbox/
    git -C {{repo}} describe --always --dirty > inputs/tuckbox/SOURCE

# Fetch a published tuckbox release into inputs/tuckbox/, tarball included (its size is shown)
fetch-tuckbox-release tag:
    #!/bin/bash
    set -euo pipefail
    name=tuckbox-{{tag}}.tar.gz
    url=https://github.com/arcanaland/tuckbox/releases/download/{{tag}}
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    curl -fsSL --remote-name-all --output-dir "$work" "$url/$name" "$url/$name.sha256"
    (cd "$work" && sha256sum --check --strict "$name.sha256")
    rm -rf inputs/tuckbox && mkdir -p inputs/tuckbox
    tar -xzf "$work/$name" -C inputs/tuckbox --strip-components=1
    mv "$work/$name" inputs/tuckbox/
    echo {{tag}} > inputs/tuckbox/SOURCE

# Copy the McElroy and Waite texts into inputs/esoterica/ (default: from the sibling checkout)
fetch-esoterica repo="../esoterica":
    rm -rf inputs/esoterica && mkdir -p inputs/esoterica
    cp {{repo}}/sources/mcelroy/dist/mcelroy-*.toml {{repo}}/sources/waite/dist/waite-*.toml inputs/esoterica/

# Render inputs/ into _site/
build art="../reference-decks" look="../web/look":
    uv run --frozen cardstock build --input inputs/tuckbox --esoterica inputs/esoterica --art {{art}} --look {{look}} --out _site

# Build and serve on 127.0.0.1, rebuilding when the copy changes
serve port="8000" art="../reference-decks" look="../web/look":
    uv run --frozen cardstock serve --input inputs/tuckbox --esoterica inputs/esoterica --art {{art}} --look {{look}} --port {{port}}

# Serve the site locally with assets from local library
serve-library port="8000" library=(home_directory() / ".local/share/tarot/decks") art="../reference-decks" look="../web/look":
    uv run --frozen cardstock serve --library {{library}} --input inputs/tuckbox --esoterica inputs/esoterica --art {{art}} --look {{look}} --port {{port}}
