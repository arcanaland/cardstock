"""The decks curated for the site."""

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path


class CuratedError(Exception):
    """A curated.toml that can't be used."""


def _check_uuid(text: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", text):
        raise ValueError(f"{text!r} is not a deck's UUID")


@dataclass(frozen=True, slots=True)
class Curated:
    """Decks are named by UUID. One that the export doesn't have is skipped."""

    card_pages: str | None = None  # the deck the card pages show
    videos: tuple[str, ...] = ()  # whose players are at the top of the index, in order

    def __post_init__(self) -> None:
        for uuid in self.decks:
            _check_uuid(uuid)

    @property
    def decks(self) -> tuple[str, ...]:
        """Every deck named, once."""
        shown = () if self.card_pages is None else (self.card_pages,)
        return tuple(dict.fromkeys((*shown, *self.videos)))


def read_curated(path: Path) -> Curated:
    try:
        table = tomllib.loads(path.read_text())
        return Curated(videos=tuple(table.pop("videos", ())), **table)
    except (ValueError, TypeError, AttributeError) as e:
        raise CuratedError(f"{path}: {e}") from e
