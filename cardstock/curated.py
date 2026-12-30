"""The decks and videos curated for the site."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path


class CuratedError(Exception):
    """A curated.toml that can't be used."""


def is_youtube_id(text: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9_-]{11}", text) is not None


def _check_uuid(text: str) -> None:
    if not re.fullmatch(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}", text):
        raise ValueError(f"{text!r} is not a deck's UUID")


@dataclass(frozen=True, slots=True)
class GuestVideo:
    """A video by someone other than the deck's publisher or artist."""

    youtube_id: str
    creator: str
    channel: str

    def __post_init__(self) -> None:
        if not is_youtube_id(self.youtube_id):
            raise ValueError(f"{self.youtube_id!r} is not a YouTube video's ID")
        if not self.creator.strip():
            raise ValueError(f"the video {self.youtube_id} has no creator")
        if not self.channel.startswith("https://"):
            raise ValueError(f"{self.channel!r} is not an https:// link")


@dataclass(frozen=True, slots=True)
class Curated:
    """Decks are named by UUID. One that the export doesn't have is skipped."""

    card_pages: str | None = None  # the deck the card pages show
    featured: tuple[str, ...] = ()  # at the top of the index, in order
    guest_videos: Mapping[str, GuestVideo] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for uuid in self.decks:
            _check_uuid(uuid)

    @property
    def decks(self) -> tuple[str, ...]:
        """Every deck named, once."""
        shown = () if self.card_pages is None else (self.card_pages,)
        return tuple(dict.fromkeys((*shown, *self.featured, *self.guest_videos)))


def read_curated(path: Path) -> Curated:
    try:
        table = tomllib.loads(path.read_text())
        videos = table.pop("guest_videos", {})
        return Curated(
            featured=tuple(table.pop("featured", ())),
            guest_videos={uuid: GuestVideo(**video) for uuid, video in videos.items()},
            **table,
        )
    except (ValueError, TypeError, AttributeError) as e:
        raise CuratedError(f"{path}: {e}") from e
