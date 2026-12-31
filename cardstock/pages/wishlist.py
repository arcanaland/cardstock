"""The wishlist: a hidden row for every deck. wishlist.js shows the ones a visitor saved."""

from dataclasses import dataclass

from cardstock.arcana import Deck
from cardstock.formats import year
from cardstock.materials import Materials
from cardstock.urls import canonical_url


@dataclass(frozen=True)
class Item:
    """One deck that could be on the list."""

    deck: Deck
    url: str
    link: str  # the whole address, for a file that is read elsewhere
    year: str | None
    ids: list[str]
    names: list[str]


def _item(materials: Materials, deck: Deck) -> Item:
    url = materials.deck_url(deck)
    return Item(
        deck,
        url,
        canonical_url(url),
        year(deck.published_date),
        materials.deck_ids(deck),
        materials.deck_names(deck),
    )


def context(materials: Materials) -> dict[str, object]:
    decks = sorted(materials.export.decks, key=lambda d: d.name.casefold())
    return {
        "current": "wishlist",
        "title": materials.copy.label("wishlist-heading"),
        "items": [_item(materials, d) for d in decks],
    }
