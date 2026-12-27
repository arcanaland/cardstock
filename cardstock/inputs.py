"""Inputs from tuckbox"""

import re
from dataclasses import dataclass
from pathlib import Path

from cardstock.arcana import Deck, PackageError, load_record

# A release tag: its date, then a count from the second release that day
RELEASE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(\.([2-9]|[1-9][0-9]+))?")


@dataclass(frozen=True)
class Export:
    decks: tuple[Deck, ...]
    source: str | None  # the SOURCE file: which release or commit the records are from
    archive_bytes: int | None = None  # the size of the release's tarball, when it's there

    @property
    def release(self) -> str | None:
        """The release tag, or None for a build of anything else."""
        return self.source if RELEASE.fullmatch(self.source or "") else None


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

    source_file = directory / "SOURCE"
    source = source_file.read_text().strip() if source_file.is_file() else None
    archive = directory / f"tuckbox-{source}.tar.gz"

    return Export(decks, source, archive.stat().st_size if archive.is_file() else None)
