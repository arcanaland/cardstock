"""The index: every deck, some of them featured."""

from dataclasses import dataclass

from cardstock.arcana import Deck
from cardstock.art import Art
from cardstock.color import compress, gradient
from cardstock.formats import tradition, year
from cardstock.materials import Materials
from cardstock.tiles import Tile, bands, tile

# The index's fanned cards: the Fool left, the World right, the Magician in front (last, on top)
FAN = (("l", "major_arcana.00"), ("r", "major_arcana.21"), ("m", "major_arcana.01"))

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
    art: Art | None
    fan: tuple[tuple[str, Tile], ...]


def _item(materials: Materials, deck: Deck) -> Item:
    art = materials.joined.art.get(deck.uuid)
    row = compress(bands(deck.cards), ROW_STRIPES)
    by_key = {c.key: c for c in deck.cards}
    fan = tuple((cls, tile(by_key[k], art)) for cls, k in FAN if k in by_key)
    return Item(
        deck,
        materials.deck_url(deck),
        year(deck.published_date),
        tradition(deck.pattern),
        gradient(row) if row else None,
        art,
        fan,
    )


def context(materials: Materials) -> dict[str, object]:
    items = [_item(materials, d) for d in materials.export.decks]
    by_uuid = {it.deck.uuid: it for it in items}
    gallery = [by_uuid[uuid] for uuid in materials.curated.featured if uuid in by_uuid]

    rest = sorted(
        (it for it in items if it.deck.uuid not in materials.curated.featured),
        key=lambda it: it.deck.name.casefold(),
    )

    groups = (
        ("index-group-art", [it for it in rest if it.art]),
        ("index-group-palette", [it for it in rest if not it.art and it.deck.has_colors]),
        (
            "index-group-metadata",
            [it for it in rest if not it.art and not it.deck.has_colors],
        ),
    )

    return {
        "current": "index",
        "title": None,
        "summary": materials.copy.label("home-description"),
        "gallery": gallery,
        "rest": rest,
        "groups": [(key, group) for key, group in groups if group],
    }
