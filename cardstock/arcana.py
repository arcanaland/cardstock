"""Wrappers around libarcana."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import arcana_tarot as arcana

SUITS = ("wands", "cups", "swords", "pentacles")
RANKS = (
    *("ace", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"),
    *("page", "knight", "queen", "king"),
)

CANONICAL_CARDS = (
    *(f"major_arcana.{n:02}" for n in range(22)),
    *(f"minor_arcana.{suit}.{rank}" for suit in SUITS for rank in RANKS),
)


class PackageError(Exception):
    """A package that can't be read."""


@dataclass(frozen=True)
class Swatch:
    """One palette entry."""

    hex: str
    weight: float


@dataclass(frozen=True)
class Card:
    key: str  # canonical id, or a variant reference (major_arcana.06:two_women)
    name: str
    number: str  # what's printed as the numeral, "" when there's none
    swatches: tuple[Swatch, ...]
    extra: bool = False  # beyond the usual 78
    rating: tuple[tuple[str, str], ...] = ()  # this card's own OARS attributes
    variants: tuple["Card", ...] = ()  # its other artwork, without the default
    alt: bool = False  # a variant with the same name as its card
    unnamed: bool = False  # its record says that its art shows no name, and gives none


@dataclass(frozen=True)
class Section:
    key: str  # "major_arcana" or a suit key
    title: str | None
    cards: tuple[Card, ...]

    @property
    def canonical_title(self) -> str | None:
        """The canonical name of a suit the deck renames, otherwise None."""
        canonical = self.key.capitalize()
        renamed = self.title is not None and self.title.casefold() != canonical.casefold()
        return canonical if renamed else None


@dataclass(frozen=True)
class Rank:
    key: str
    title: str

    @property
    def canonical_title(self) -> str | None:
        """The canonical name of a rank the deck renames, otherwise None."""
        canonical = self.key.capitalize()
        renamed = self.key in RANKS and self.title.casefold() != canonical.casefold()
        return canonical if renamed else None


@dataclass(frozen=True)
class Rights:
    attribution: str | None
    copyright: str | None
    license: str | None
    rights_status: str | None


@dataclass(frozen=True)
class Link:
    url: str
    title: str | None


@dataclass(frozen=True)
class Recording:
    """One of a record's videos. Later releases of tuckbox can have other values."""

    url: str
    posted_by: str  # "publisher", "artist" or "creator", who is anyone else
    kind: str  # "flip-through" (shows every card), "trailer" or "partial"


@dataclass(frozen=True)
class Deck:
    uuid: str
    identifier: str
    name: str
    description: str | None
    artist: str | None
    creator: str | None
    publisher: str | None
    published_date: str | None
    card_size_mm: tuple[float, float] | None
    aspect_ratio: float | None
    pattern: str | None
    pips: str | None  # "scenic" or "emblematic", or None if its record doesn't say
    artwork_language: tuple[str, ...]
    sections: tuple[Section, ...]
    ranks: tuple[Rank, ...]  # those its minors have
    backs: tuple[Card, ...]
    rating: tuple[tuple[str, str], ...]
    rights: Rights
    surrogate_for: str | None
    homepage: str | None
    buy: str | None
    artist_url: str | None
    publisher_url: str | None
    product_ids: tuple[tuple[str, str], ...]
    videos: tuple[Recording, ...]  # the preferred ones first
    card_list: Link | None  # a page that shows or lists every card
    toml: str  # its deck.toml as written, comments included

    @property
    def cards(self) -> tuple[Card, ...]:
        return tuple(c for s in self.sections for c in s.cards)

    @property
    def card_count(self) -> int:
        """How many cards come in the deck, variants included."""
        return sum(1 + len(c.variants) for c in self.cards)

    @property
    def has_colors(self) -> bool:
        """Whether any card has a palette."""
        return any(shown.swatches for c in self.cards for shown in (c, *c.variants))


@dataclass(frozen=True)
class Artwork:
    """A package with art."""

    path: Path
    identifier: str
    redistribution: str
    rights: Rights


def _rating(ratings: arcana.content_ratings) -> tuple[tuple[str, str], ...]:
    oars = ratings.oars
    if oars is None:
        return ()

    return tuple(
        (str(attr.name), str(level.name)) for attr, level in oars.items() if level is not None
    )


def _swatches(surrogate: arcana.surrogate_file | None) -> tuple[Swatch, ...]:
    if surrogate is None:
        return ()

    palette = [str(c.hex) for c in surrogate.palette]
    weights = [float(w) for w in surrogate.palette_weights or []] or [1.0] * len(palette)
    total = sum(weights) or 1.0

    return tuple(Swatch(h, w / total) for h, w in zip(palette, weights, strict=False))


def _number(card: arcana.card, key: str) -> str:
    if card.declared.unnumbered:
        return ""

    if card.number is not None:
        return str(card.number)

    kind, _, slot = key.partition(".")
    return str(int(slot)) if kind == "major_arcana" and slot.isdecimal() else ""


def _variants(card: arcana.card, key: str, number: str) -> tuple[Card, ...]:
    """A card's artwork besides its default, which the card itself shows."""
    out = []
    for v in card.variants:
        if v.key == card.default_variant:
            continue
        declared = v.declared
        if declared.unnumbered:
            printed = ""
        else:
            printed = number if declared.number is None else str(declared.number)
        out.append(
            Card(
                key=f"{key}:{v.key}",
                name=v.display_name,
                number=printed,
                swatches=_swatches(card.surrogate(v.key)),
                rating=_rating(declared.content_rating),
                alt=v.display_name.casefold() == card.display_name.casefold(),
                unnamed=declared.unnamed and not v.display_name,
            )
        )
    return tuple(out)


def _rights(m: arcana.deck_metadata) -> Rights:
    return Rights(m.attribution, m.copyright, m.license, m.rights_status)


def _videos(manifest: dict[str, Any]) -> tuple[Recording, ...]:
    """tuckbox's own table, which libarcana has no accessor for."""
    found = manifest.get("app", {}).get("land.arcana.decks", {}).get("videos", [])
    return tuple(Recording(v["url"], v["posted_by"], v["kind"]) for v in found)


def load_record(directory: Path) -> Deck:
    """Read one of tuckbox's built records, a deck directory without art."""
    try:
        deck = arcana.load_deck(directory)
    except arcana.deck_error as e:
        raise PackageError(f"{directory}: {e}") from e

    m = deck.metadata
    if m.identifier is None:
        raise PackageError(f"{directory}: the deck has no identifier")
    majors: list[Card] = []
    minors: dict[str, list[Card]] = {}
    for c in deck.cards:
        key = str(c.canonical_id())
        major = key.startswith("major_arcana.")
        number = _number(c, key)
        card = Card(
            key=key,
            name=c.display_name,
            number=number,
            swatches=_swatches(c.surrogate()),
            extra=key not in CANONICAL_CARDS,
            rating=_rating(c.declared.content_rating),
            variants=_variants(c, key, number),
            unnamed=c.declared.unnamed and not c.display_name,
        )
        if major:
            majors.append(card)
        else:
            minors.setdefault(key.split(".")[1], []).append(card)

    sections = [Section("major_arcana", None, tuple(majors))]
    sections += [
        Section(s.key, s.name, tuple(minors[s.key])) for s in deck.suits if s.key in minors
    ]

    used = {c.key.rsplit(".", 1)[1] for cards in minors.values() for c in cards}
    ranks = tuple(Rank(r.key, r.name) for r in deck.ranks if r.key in used)

    backs = tuple(
        Card(
            key=f"card_backs.{b.id}",
            name="" if b.id == "default" else b.name,
            number="",
            swatches=_swatches(b.surrogate),
        )
        for b in deck.card_backs
    )

    def related(rel: str) -> str | None:
        return next((r.target for r in m.related if r.rel_name == rel), None)

    def titled(rel: str) -> Link | None:
        found = next((found for found in m.links if found.rel_name == rel), None)
        return None if found is None else Link(found.url, found.title)

    def link(rel: str) -> str | None:
        found = titled(rel)
        return None if found is None else found.url

    manifest = tomllib.loads(deck.source_toml())

    size = m.card_size_mm
    return Deck(
        uuid=m.identifier.rsplit("/", 1)[-1],
        identifier=m.identifier,
        name=m.name,
        description=m.description,
        artist=m.artist,
        creator=m.creator,
        publisher=m.publisher,
        published_date=m.published_date,
        card_size_mm=(size.width, size.height) if size is not None else None,
        # libarcana gives the format's default when the record has none
        aspect_ratio=m.aspect_ratio if "aspect_ratio" in manifest["deck"] else None,
        pattern=related("pattern"),
        pips=None if m.pips == arcana.pip_style.unstated else m.pips.name,
        artwork_language=tuple(m.artwork_language),
        sections=tuple(sections),
        ranks=ranks,
        backs=backs,
        rating=_rating(m.content_rating),
        rights=_rights(m),
        surrogate_for=related("surrogate_for"),
        homepage=link("homepage"),
        buy=link("buy"),
        artist_url=link("artist"),
        publisher_url=link("publisher"),
        product_ids=tuple((p.scheme_name, p.value) for p in m.product_ids),
        videos=_videos(manifest),
        card_list=titled("x_card_list"),
        # Not source_toml(), which drops comments and sorts the keys
        toml=(directory / "deck.toml").read_bytes().decode(),
    )


def seat(key: str, from_pattern: str | None, to_pattern: str | None) -> str | None:
    """Where a card of one pattern is in another, or None if that isn't known."""
    found = arcana.seat_card(
        arcana.card_id.parse(key), from_pattern=from_pattern or "", to_pattern=to_pattern or ""
    )
    if found.outcome == arcana.seating_outcome.unknown_pair:
        return None
    return found.at.to_canonical()


def read_artwork(package: Path) -> Artwork | None:
    """A deck directory with art (e.g., a reference-decks package)."""
    try:
        m = arcana.load_deck(package).metadata
    except arcana.deck_error:
        return None

    if m.identifier is None:  # nothing can name it as the deck it's a surrogate for
        return None

    return Artwork(package, m.identifier, m.redistribution.name, _rights(m))
