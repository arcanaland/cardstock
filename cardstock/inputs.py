"""Inputs from tuckbox"""

from dataclasses import dataclass
from pathlib import Path

from cardstock.arcana import Deck, PackageError, load_record


@dataclass(frozen=True)
class Export:
    decks: tuple[Deck, ...]
    source: str | None  # the SOURCE file: which commit built the records


def read_export(directory: Path) -> Export:
    records = sorted(p for p in directory.glob("records/*/*") if p.is_dir())
    if not records:
        raise PackageError(f"{directory}: no deck folders under records/")

    decks = tuple(load_record(p) for p in records)
    seen: dict[str, Path] = {}

    for deck, path in zip(decks, records, strict=True):
        if deck.uuid in seen:
            raise PackageError(f"{path}: same identifier as {seen[deck.uuid]}")
        seen[deck.uuid] = path

    source = directory / "SOURCE"

    return Export(decks, source.read_text().strip() if source.is_file() else None)
