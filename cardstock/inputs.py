"""Inputs from tuckbox"""

import json
import re
from dataclasses import dataclass
from pathlib import Path

from cardstock.arcana import Deck, PackageError, load_record

# A release tag: its date, then a count from the second release that day
RELEASE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(\.([2-9]|[1-9][0-9]+))?")


NAMES_FORMAT = "land.arcana.decks/names/1"
# A name is a directory of the site and a word in _redirects
NAME = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?")


@dataclass(frozen=True)
class Names:
    """names.json: what each record is called, and was."""

    decks: dict[str, str]  # live UUID -> current name
    names: dict[str, str]  # every name ever given -> live or withdrawn UUID
    merged: dict[str, str]  # merged-away UUID -> live or withdrawn UUID
    tombstones: dict[str, str]  # withdrawn UUID -> date
    reserved: frozenset[str]  # names no deck can have

    def ids(self, uuid: str) -> list[str]:
        """A live deck's UUID, then those of the records merged into it."""
        return [uuid, *sorted(old for old, to in self.merged.items() if to == uuid)]

    def ever(self, uuid: str) -> list[str]:
        """Every name a live deck has had."""
        had = {name for name, to in self.names.items() if to == uuid}
        return sorted(had | {self.decks[uuid]})

    def redirects(self) -> dict[str, str]:
        """Every other path of a live deck -> its page. A withdrawn deck has no page."""
        paths = {f"/id/{uuid}": uuid for uuid in self.decks}
        paths |= {f"/id/{old}": uuid for old, uuid in self.merged.items()}
        paths |= {
            f"/{name}": uuid
            for name, uuid in self.names.items()
            if self.decks.get(uuid) != name
        }
        return {
            path: f"/{self.decks[uuid]}/"
            for path, uuid in sorted(paths.items())
            if uuid in self.decks
        }


@dataclass(frozen=True)
class Export:
    decks: tuple[Deck, ...]
    source: str | None  # the SOURCE file: which release or commit the records are from
    archive_bytes: int | None = None  # the size of the release's tarball, when it's there
    names: Names | None = None  # None without a names.json

    @property
    def release(self) -> str | None:
        """The release tag, or None for a build of anything else."""
        return self.source if RELEASE.fullmatch(self.source or "") else None


def read_names(path: Path) -> Names:
    try:
        document = json.loads(path.read_text())
        found = document["format"]
        if found != NAMES_FORMAT:
            raise PackageError(f"{path}: format {found!r}, not {NAMES_FORMAT!r}")
        names = Names(
            decks=dict(document["decks"]),
            names=dict(document["names"]),
            merged=dict(document["merged"]),
            tombstones=dict(document["tombstones"]),
            reserved=frozenset(document["reserved"]),
        )
    except (ValueError, KeyError, TypeError) as e:
        raise PackageError(f"{path}: not a names file ({e!r})") from e

    for name in (*names.decks.values(), *names.names):
        if not NAME.fullmatch(name):
            raise PackageError(f"{path}: {name!r} can't be a path")
        if name in names.reserved:
            raise PackageError(f"{path}: the name {name!r} is reserved")

    if len(set(names.decks.values())) != len(names.decks):
        raise PackageError(f"{path}: two decks have the same name")

    for old, uuid in (names.names | names.merged).items():
        if uuid not in names.decks and uuid not in names.tombstones:
            raise PackageError(f"{path}: {old} leads to {uuid}, which isn't a deck")

    return names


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

    names_file = directory / "names.json"
    names = read_names(names_file) if names_file.is_file() else None

    if names is not None:
        for uuid in seen.keys() - names.decks.keys():
            raise PackageError(f"{seen[uuid]}: no name in {names_file}")
        for uuid in names.decks.keys() - seen.keys():
            raise PackageError(f"{names_file}: no deck folder for {uuid}")

    source_file = directory / "SOURCE"
    source = source_file.read_text().strip() if source_file.is_file() else None
    archive = directory / f"tuckbox-{source}.tar.gz"

    size = archive.stat().st_size if archive.is_file() else None

    return Export(decks, source, size, names)
