"""The index: a few videos, then a table of every deck."""

from dataclasses import dataclass

from cardstock.arcana import Deck
from cardstock.color import compress, gradient
from cardstock.formats import tradition, year
from cardstock.materials import Materials
from cardstock.pages.video import Video, video
from cardstock.tiles import bands

# The most stripes in a palette in the index's table (120px wide)
ROW_STRIPES = 40


@dataclass(frozen=True)
class Item:
    """One deck on the index."""

    deck: Deck
    url: str
    year: str | None
    tradition: str
    gradient: str | None  # None for a deck without palettes
    video: Video | None  # what its page plays


def _item(materials: Materials, deck: Deck) -> Item:
    row = compress(bands(deck.cards), ROW_STRIPES)
    return Item(
        deck,
        materials.deck_url(deck),
        year(deck.published_date),
        tradition(deck.pattern),
        gradient(row) if row else None,
        video(deck),
    )


def context(materials: Materials) -> dict[str, object]:
    items = [_item(materials, d) for d in materials.export.decks]
    by_uuid = {it.deck.uuid: it for it in items}
    players = [by_uuid[uuid] for uuid in materials.curated.videos if uuid in by_uuid]

    return {
        "current": "index",
        "title": materials.copy.label("index-page-title"),
        "summary": materials.copy.label("home-description"),
        "players": [it for it in players if it.video],
        "items": sorted(items, key=lambda it: it.deck.name.casefold()),
    }
