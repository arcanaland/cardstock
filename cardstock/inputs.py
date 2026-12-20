"""An export directory: tuckbox's built packages, and a SOURCE file naming what built them.

`cardstock build` never knows where the directory came from. `just fetch-tuckbox` makes one;
a Catalog reader will replace it.
"""

from dataclasses import dataclass
from pathlib import Path

from cardstock.arcana import Deck, PackageError, load_package


@dataclass(frozen=True)
class Export:
    decks: tuple[Deck, ...]
    source: str | None  # the SOURCE file: which commit built the packages


def read_export(directory: Path, cache: Path) -> Export:
    containers = sorted(directory.glob("*.tarotdeck"))
    if not containers:
        raise PackageError(f"{directory}: no .tarotdeck packages")
    decks = tuple(load_package(p, cache) for p in containers)
    seen: dict[str, Path] = {}
    for deck, path in zip(decks, containers, strict=True):
        if deck.uuid in seen:
            raise PackageError(f"{path}: same identifier as {seen[deck.uuid]}")
        seen[deck.uuid] = path
    source = directory / "SOURCE"
    return Export(decks, source.read_text().strip() if source.is_file() else None)
