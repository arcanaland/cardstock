"""Functions to join art to tuckbox records."""

import json
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from PIL import Image

from cardstock import thumbnails
from cardstock.arcana import Artwork, Deck, Rights, read_artwork

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".avif"}
_ROOT = re.compile(r"h[1-9][0-9]*")

# Temporary for testing (famous last words)
_UNINDEXED = {
    "land.arcana/deck/rider-waite-smith": (
        "https://github.com/arcanaland/reference-decks/releases/download/"
        "rider-waite-smith/v2.2/rider-waite-smith-2.2.tarotdeck"
    ),
}


@dataclass(frozen=True)
class Art:
    package: str  # the package's identifier
    slug: str  # its directory under /_/art/
    small: dict[str, str]  # card key -> thumbnail URL (the grid and the index)
    large: dict[str, str]  # card key -> URL, from the largest h<N>/ root (the lightbox)
    thumbnails: dict[str, Path]  # thumbnail URL -> the image to make it from
    root: Path  # the largest root, copied into the site or linked to
    rights: Rights
    download: str | None  # a released package's URL
    linked: bool = False  # link to the root instead of copying it

    def large_size(self, key: str) -> tuple[int, int]:
        """The width and height of a card's large image."""
        path = self.large[key].removeprefix(f"{ASSETS}/art/{self.slug}/")
        with Image.open(self.root.parent / path) as image:
            return image.size


@dataclass
class Join:
    art: dict[str, Art] = field(default_factory=dict)  # deck uuid -> its art
    refused: dict[str, str] = field(default_factory=dict)  # deck uuid -> why not
    unused: dict[str, str] = field(default_factory=dict)  # library folder -> why not


# Dir where the live assets files are
ASSETS = "/_"


def _image_roots(package: Path) -> list[Path]:
    roots = [p for p in package.iterdir() if p.is_dir() and _ROOT.fullmatch(p.name)]
    return sorted(roots, key=lambda p: int(p.name[1:]))


def _images(root: Path) -> dict[str, Path]:
    """card key -> its image"""
    return {
        ".".join(p.relative_to(root).with_suffix("").parts): p
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
    }


def _thumbnail_root(roots: list[Path]) -> Path:
    """The smallest root that needn't be scaled up, or the largest there is."""
    return next((r for r in roots if int(r.name[1:]) >= thumbnails.HEIGHT), roots[-1])


def _thumbnail_url(slug: str, image: Path, root: Path) -> str:
    path = image.relative_to(root).with_suffix(thumbnails.SUFFIX)
    return f"{ASSETS}/art/{slug}/thumbnails/{path.as_posix()}"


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


def _art(pkg: Artwork, roots: list[Path], slug: str) -> Art:
    largest = roots[-1]
    source = _thumbnail_root(roots)
    sources = _images(source)
    small = {key: _thumbnail_url(slug, p, source) for key, p in sources.items()}

    return Art(
        package=pkg.identifier,
        slug=slug,
        small=small,
        large={
            key: f"{ASSETS}/art/{slug}/{p.relative_to(pkg.path).as_posix()}"
            for key, p in _images(largest).items()
        },
        thumbnails={small[key]: p for key, p in sources.items()},
        root=largest,
        rights=pkg.rights,
        download=None,
    )


def join(decks: list[Deck], reference: Path | None, library: Path | None = None) -> Join:
    """Find each deck's art. `library` is for a site only its owner sees: any terms will do."""
    result = Join()

    if reference is not None:
        _join_reference(result, decks, reference)

    if library is not None:
        _join_library(result, decks, library)

    return result


def _join_reference(result: Join, decks: list[Deck], reference: Path) -> None:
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

        art = _art(pkg, roots, pkg.path.name)
        result.art[deck.uuid] = replace(art, download=releases.get(target))


def _join_library(result: Join, decks: list[Deck], library: Path) -> None:
    """Add art from a deck library, for the decks that don't have any yet."""
    by_record = {d.identifier: d for d in decks}
    by_package = {d.surrogate_for: d for d in decks if d.surrogate_for is not None}

    for manifest in sorted(library.glob("*/deck.toml")):
        folder = manifest.parent
        pkg = read_artwork(folder)

        if pkg is None:
            result.unused[folder.name] = "can't be read, or has no identifier"
            continue

        roots = _image_roots(folder)

        if not roots:
            result.unused[folder.name] = "no image root"
            continue

        named = (by_record[r] for r in pkg.records if r in by_record)
        deck = next(named, None) or by_package.get(pkg.identifier)

        if deck is None:
            result.unused[folder.name] = (
                f"no such record: {', '.join(pkg.records)}"
                if pkg.records
                else "names no record"
            )
            continue

        if (found := result.art.get(deck.uuid)) is not None:
            result.unused[folder.name] = f"{deck.name} already has art from {found.package}"
            continue

        # By UUID, as a folder here can have the name of a reference package, or any other
        art = _art(pkg, roots, f"library/{deck.uuid}")
        result.art[deck.uuid] = replace(art, linked=True)
        result.refused.pop(deck.uuid, None)
