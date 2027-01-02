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

# Look up the channels of creators' videos with yt-dlp, for content/channels.toml
fetch-channels records="inputs/tuckbox/records":
    uv run --frozen python -m scripts.fetch_channels {{records}}

# Regenerate the dithered card art (default: with the sibling web checkout's script and scans)
dither web="../web":
    #!/bin/bash
    set -euo pipefail
    work=$(mktemp -d)
    trap 'rm -rf "$work"' EXIT
    mkdir "$work/scripts" "$work/decks"
    cp {{web}}/scripts/dither "$work/scripts/"
    cp scripts/dither.toml "$work/decks/"
    export LINE_ART="${LINE_ART:-$(realpath {{web}})/WIP/Waite-Smith-original-tarot-line-art}"
    "$work/scripts/dither"
    art="$work/decks/content/assets/dither"
    scripts/sky "$art"
    rm "$art/queen-of-swords-silhouette.webp" # only the sky needs it
    mkdir -p cardstock/static/dither
    cp "$art"/*.webp cardstock/static/dither/

# Render inputs/ into _site/
build art="../reference-decks" look="../web/look":
    uv run --frozen cardstock build --input inputs/tuckbox --esoterica inputs/esoterica --art {{art}} --look {{look}} --out _site

# Build and serve on 127.0.0.1, rebuilding when the copy changes
serve port="8000" art="../reference-decks" look="../web/look":
    uv run --frozen cardstock serve --input inputs/tuckbox --esoterica inputs/esoterica --art {{art}} --look {{look}} --port {{port}}

# Like serve, but build the records in a tuckbox checkout, and rebuild when they change
serve-tuckbox repo="../tuckbox" port="8000" art="../reference-decks" look="../web/look":
    uv run --frozen cardstock serve --tuckbox {{repo}} --esoterica inputs/esoterica --art {{art}} --look {{look}} --port {{port}}
