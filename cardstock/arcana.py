"""The only module that imports libarcana.

Everything the site shows about a deck comes through here: card names, numbers, palettes and
rights.
The rest of cardstock sees plain dataclasses and never a libarcana object.

libarcana 0.5.2 opens a deck directory only, not a `.tarotdeck` container, so containers are
unzipped into a cache keyed by their hash. That stopgap lives here alone, so it goes in one
place when libarcana can open containers itself.
"""

import hashlib
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

import arcana_tarot as arcana


class PackageError(Exception):
    """A package that can't be read. The build stops on it."""


@dataclass(frozen=True)
class Swatch:
    """One palette entry: its colour and its share of the card (the weights sum to 1)."""

    hex: str
    weight: float


@dataclass(frozen=True)
class Card:
    key: str  # canonical id, e.g. "major_arcana.00" or "card_backs.default"
    name: str
    number: str  # what's printed as the numeral, "" when there's none
    swatches: tuple[Swatch, ...]
    extra: bool = False  # a major beyond the 22
    rating: tuple[tuple[str, str], ...] = ()  # this card's own OARS attributes


@dataclass(frozen=True)
class Section:
    key: str  # "major_arcana" or a suit key
    title: str | None  # None for the majors: the template supplies the heading
    cards: tuple[Card, ...]


@dataclass(frozen=True)
class Rights:
    attribution: str | None
    copyright: str | None
    license: str | None
    rights_status: str | None


@dataclass(frozen=True)
class Deck:
    uuid: str
    identifier: str
    name: str
    artist: str | None
    creator: str | None
    publisher: str | None
    published_date: str | None
    card_size_mm: tuple[float, float] | None
    aspect_ratio: float | None
    pattern: str | None
    artwork_language: tuple[str, ...]
    sections: tuple[Section, ...]
    backs: tuple[Card, ...]
    rating: tuple[tuple[str, str], ...]
    rights: Rights
    surrogate_for: str | None
    buy: str | None
    product_ids: tuple[tuple[str, str], ...]

    @property
    def cards(self) -> tuple[Card, ...]:
        return tuple(c for s in self.sections for c in s.cards)


@dataclass(frozen=True)
class Artwork:
    """A package with art, as far as the art join needs it."""

    path: Path
    identifier: str
    redistribution: str
    rights: Rights


def _unzip(container: Path, cache: Path) -> Path:
    digest = hashlib.sha256(container.read_bytes()).hexdigest()
    target = cache / digest
    if target.is_dir():
        return target
    staging = cache / f".{digest}.tmp"
    shutil.rmtree(staging, ignore_errors=True)
    try:
        with zipfile.ZipFile(container) as z:
            for info in z.infolist():
                dest = (staging / info.filename).resolve()
                if staging.resolve() not in dest.parents:
                    raise PackageError(
                        f"{container}: member {info.filename!r} escapes the package"
                    )
            z.extractall(staging)
    except zipfile.BadZipFile as e:
        shutil.rmtree(staging, ignore_errors=True)
        raise PackageError(f"{container}: not a zip container ({e})") from e
    staging.rename(target)
    return target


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


def _number(card: arcana.card, major: bool) -> str:
    if card.declared.unnumbered:
        return ""
    if card.number is not None:
        return str(card.number)
    if major and card.position is not None:
        return str(card.position)
    return ""


def _rights(m: arcana.deck_metadata) -> Rights:
    return Rights(m.attribution, m.copyright, m.license, m.rights_status)


def load_package(container: Path, cache: Path) -> Deck:
    """Read one of tuckbox's built packages."""
    root = _unzip(container, cache)
    try:
        deck = arcana.load_deck(root)
    except arcana.deck_error as e:
        raise PackageError(f"{container}: {e}") from e

    m = deck.metadata
    majors: list[Card] = []
    minors: dict[str, list[Card]] = {}
    for c in deck.cards:
        key = str(c.canonical_id())
        major = key.startswith("major_arcana.")
        card = Card(
            key=key,
            name=c.display_name,
            number=_number(c, major),
            swatches=_swatches(c.surrogate()),
            extra=major and c.id.is_custom(),
            rating=_rating(c.declared.content_rating),
        )
        if major:
            majors.append(card)
        else:
            minors.setdefault(key.split(".")[1], []).append(card)

    sections = [Section("major_arcana", None, tuple(majors))]
    sections += [
        Section(s.key, s.name, tuple(minors[s.key])) for s in deck.suits if s.key in minors
    ]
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

    size = m.card_size_mm
    return Deck(
        uuid=m.identifier.rsplit("/", 1)[-1],
        identifier=m.identifier,
        name=m.name,
        artist=m.artist,
        creator=m.creator,
        publisher=m.publisher,
        published_date=m.published_date,
        card_size_mm=(size.width, size.height) if size is not None else None,
        aspect_ratio=m.aspect_ratio,
        pattern=related("pattern"),
        artwork_language=tuple(m.artwork_language),
        sections=tuple(sections),
        backs=backs,
        rating=_rating(m.content_rating),
        rights=_rights(m),
        surrogate_for=related("surrogate_for"),
        buy=next((link.url for link in m.links if link.rel_name == "buy"), None),
        product_ids=tuple((p.scheme_name, p.value) for p in m.product_ids),
    )


def read_artwork(package: Path) -> Artwork | None:
    """A deck directory with art (a reference-decks package), or None if it won't load."""
    try:
        m = arcana.load_deck(package).metadata
    except arcana.deck_error:
        return None
    return Artwork(package, m.identifier, m.redistribution.name, _rights(m))
