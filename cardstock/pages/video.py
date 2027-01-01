"""The video that a deck's page plays, which the index shows too."""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlsplit

from markupsafe import Markup

from cardstock.arcana import Deck
from cardstock.materials import Materials

YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com"}


@dataclass(frozen=True)
class Video:
    youtube_id: str
    url: str  # the record's link to it
    every_card: bool  # the record says that it shows the whole deck
    credit: Markup | None = None  # for one that isn't from the deck's publisher or artist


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


def video(materials: Materials, deck: Deck) -> Video | None:
    """The official video, or else a creator's. A deck whose art is shown plays neither."""
    if deck.uuid in materials.joined.art:
        return None
    official, creators = deck.official_video, deck.card_list
    if official is not None and (found := youtube_id(official.url)) is not None:
        # With a card_list link too, that one is the flip-through
        every_card = deck.card_list_source == "flip-through" and creators is None
        return Video(found, official.url, every_card)
    if creators is not None and (found := youtube_id(creators.url)) is not None:
        credit = materials.copy.string("creator-video-credit")
        return Video(found, creators.url, True, credit)
    return None
