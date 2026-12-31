"""A card as a tile: its art, or its colors."""

from collections.abc import Iterable
from dataclasses import dataclass

from cardstock.arcana import Card
from cardstock.art import Art
from cardstock.color import Band, pooled
from cardstock.formats import UNNAMED, VARIANT_SUFFIX, numeral

DEFAULT_ASPECT = 0.58


@dataclass(frozen=True)
class Tile:
    key: str
    name: str
    numeral: str
    bands: tuple[Band, ...]
    small: str | None
    large: str | None
    suffix: str = ""
    usual: str = ""  # a renamed card's usual name


def bands(cards: tuple[Card, ...] | list[Card]) -> list[Band]:
    return pooled(Band(s.hex, s.weight) for c in cards for s in c.swatches)


def with_variants(cards: Iterable[Card]) -> list[Card]:
    """Each card, then its variants."""
    return [shown for c in cards for shown in (c, *c.variants)]


def tile(card: Card, art: Art | None) -> Tile:
    image = card.key.replace(":", ".")  # a variant's file is 06.two_women.jpg
    return Tile(
        key=card.key,
        name=card.name,
        numeral=numeral(card.number),
        bands=tuple(Band(s.hex, s.weight) for s in card.swatches),
        small=art.small.get(image) if art else None,
        large=art.large.get(image) if art else None,
        suffix=UNNAMED if card.unnamed else VARIANT_SUFFIX if card.alt else "",
    )
