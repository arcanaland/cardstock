"""Functions to join art to tuckbox records."""

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from cardstock.arcana import Artwork, Deck, Rights, read_artwork

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".avif"}
_ROOT = re.compile(r"h[1-9][0-9]*")
# Temporary, for testing: reference-decks keeps this deck out of index.json, so its release is
# named here. An index.json entry wins over it.
_UNINDEXED = {
    "land.arcana/deck/rider-waite-smith": (
        "https://github.com/arcanaland/reference-decks/releases/download/"
        "rider-waite-smith/v2.2/rider-waite-smith-2.2.tarotdeck"
    ),
}


@dataclass(frozen=True)
class Art:
    package: str  # the package's identifier
    slug: str  # its directory name
    small: dict[str, str]  # card key -> URL, from the smallest h<N>/ root (the grid)
    large: dict[str, str]  # card key -> URL, from the largest (the lightbox)
    roots: tuple[Path, ...]  # the image roots to copy into the site
    rights: Rights
    download: str | None  # a released package's URL


@dataclass
class Join:
    art: dict[str, Art] = field(default_factory=dict)  # deck uuid -> its art
    refused: dict[str, str] = field(default_factory=dict)  # deck uuid -> why not


def _image_roots(package: Path) -> list[Path]:
    roots = [p for p in package.iterdir() if p.is_dir() and _ROOT.fullmatch(p.name)]
    return sorted(roots, key=lambda p: int(p.name[1:]))


def _images(slug: str, package: Path, root: Path) -> dict[str, str]:
    out = {}

    for p in sorted(root.rglob("*")):
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES:
            key = ".".join(p.relative_to(root).with_suffix("").parts)
            out[key] = f"/art/{slug}/{p.relative_to(package).as_posix()}"

    return out


def _releases(reference: Path) -> dict[str, str]:
    """identifier -> released package URL, from reference-decks' index.json"""
    try:
        decks = json.loads((reference / "index.json").read_text())["decks"]
    except (OSError, ValueError, KeyError):
        return {}

    return {d["identifier"]: d["package"]["url"] for d in decks if "package" in d}


def packages(reference: Path) -> dict[str, Artwork]:
    out = {}

    for manifest in sorted(reference.glob("*/deck.toml")):
        a = read_artwork(manifest.parent)
        if a is not None:
            out[a.identifier] = a

    return out


def join(decks: list[Deck], reference: Path | None) -> Join:
    result = Join()

    if reference is None:
        return result

    available, releases = packages(reference), _UNINDEXED | _releases(reference)

    for deck in decks:
        target = deck.surrogate_for
        if target is None:
            continue

        pkg = available.get(target)

        if pkg is None:
            result.refused[deck.uuid] = f"{target}: no such package in {reference}"
            continue

        if pkg.redistribution != "full":
            result.refused[deck.uuid] = f"{target}: redistribution = {pkg.redistribution!r}"
            continue

        roots = _image_roots(pkg.path)

        if not roots:
            result.refused[deck.uuid] = f"{target}: no image root"
            continue

        slug = pkg.path.name

        result.art[deck.uuid] = Art(
            package=target,
            slug=slug,
            small=_images(slug, pkg.path, roots[0]),
            large=_images(slug, pkg.path, roots[-1]),
            roots=tuple(dict.fromkeys([roots[0], roots[-1]])),
            rights=pkg.rights,
            download=releases.get(target),
        )

    return result
