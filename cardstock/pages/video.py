import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from cardstock.arcana import Deck

YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com"}


@dataclass(frozen=True)
class Video:
    youtube_id: str
    url: str  # the record's link to it
    kind: str  # as in the record, e.g. "flip-through"


def youtube_id(url: str) -> str | None:
    """The ID in a link to a YouTube video, or None for any other link."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    found = ""
    if parts.hostname == "youtu.be":
        found = parts.path.removeprefix("/")
    elif parts.hostname in YOUTUBE and parts.path == "/watch":
        found = parse_qs(parts.query).get("v", [""])[0]
    return found if re.fullmatch(r"[A-Za-z0-9_-]{11}", found) else None


def _playable(deck: Deck) -> list[Video]:
    """The deck's videos that are on YouTube, in the record's order."""
    return [
        Video(found, v.url, v.kind)
        for v in deck.videos
        if (found := youtube_id(v.url)) is not None
    ]


def video(deck: Deck) -> Video | None:
    """What the main player plays: the first flip-through, or the first video without one."""
    videos = _playable(deck)
    flip_throughs = (v for v in videos if v.kind == "flip-through")
    return next(flip_throughs, videos[0] if videos else None)


def trailer(deck: Deck) -> Video | None:
    """The first trailer, for a smaller player, unless a trailer is in the main one."""
    playing = video(deck)
    if playing is None or playing.kind == "trailer":
        return None
    return next((v for v in _playable(deck) if v.kind == "trailer"), None)
