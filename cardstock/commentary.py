"""The two books the card pages quote."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from arcana_tarot import esoterica

from cardstock.arcana import CANONICAL_CARDS, PackageError

MCELROY = "land.arcana/esoterica/mcelroy-a-guide-to-tarot-card-meanings-2014"
WAITE = "land.arcana/esoterica/waite-the-pictorial-key-to-the-tarot-1910"

# What is shown, in Tarot Canvas's order. A key that isn't here is not shown
ROWS = (
    "text",
    "theme",
    "light",
    "shadow",
    "personality",
    "approach",
    "story",
    "x_mythical_spiritual",
    "affirmation",
    "questions",
    "x_note",
    "x_suit_cards",
)
ADVICE = (
    "advice.relationships",
    "advice.work",
    "advice.spirituality",
    "advice.personal_growth",
)
DIVINATION = ("advice.fortune_telling", "advice.timing")
CORRESPONDENCES = (
    "number",
    "x_numerology",
    "numerology",
    "element",
    "x_elemental_dignity",
    "elemental_dignity",
    "planet",
    "zodiac",
    "decan",
    "astrology",
    "season",
    "direction",
    "color",
    "archetype",
    "hebrew_letter",
    "hebrew_letter_meaning",
    "hebrew_letter_value",
    "x_hebrew_letter_alt",
)

REVERSED = "reversed."

type Scalar = bool | int | float | str


@dataclass(frozen=True)
class Entry:
    key: str
    items: tuple[str, ...]  # one, unless the source gives a list
    heading: str | None = None  # a symbol's, as printed

    @property
    def paragraphs(self) -> tuple[str, ...]:
        return tuple(p for item in self.items for p in item.split("\n\n"))


@dataclass(frozen=True)
class Text:
    """What a source says of one card, or of one group of cards."""

    keywords: tuple[str, ...]
    rows: tuple[Entry, ...]
    advice: tuple[Entry, ...]
    symbols: tuple[Entry, ...]
    divination: tuple[Entry, ...]
    correspondences: tuple[Entry, ...]

    def row(self, key: str) -> Entry | None:
        return next((e for e in self.rows if e.key == key), None)

    @property
    def shows(self) -> bool:
        return any(
            (self.rows, self.advice, self.symbols, self.divination, self.correspondences)
        )


@dataclass(frozen=True)
class Source:
    pattern: str  # "" when it declares none
    cards: dict[str, Text]  # canonical id -> its text
    groups: dict[str, Text]  # e.g. suits.cups

    def groups_of(self, key: str) -> list[tuple[str, Text]]:
        """What it says of the groups a card is in, narrowest first."""
        return [
            (group, self.groups[group])
            for group in _groups(key)
            if group in self.groups and self.groups[group].shows
        ]


@dataclass(frozen=True)
class Commentaries:
    mcelroy: Source
    waite: Source


def _groups(key: str) -> tuple[str, ...]:
    arcana, _, rest = key.partition(".")
    if arcana == "major_arcana":
        return ("arcana.major", "all")
    suit, rank = rest.split(".")
    kind = "court" if rank in ("page", "knight", "queen", "king") else "pip"
    return (f"suits.{suit}", f"ranks.{rank}", f"classes.{kind}", "arcana.minor", "all")


def _spelled(value: Scalar) -> str:
    return str(value).lower() if isinstance(value, bool) else str(value)


def _items(value: Scalar | Iterable[Scalar]) -> tuple[str, ...]:
    if isinstance(value, bool | int | float | str):
        return (_spelled(value),)
    return tuple(_spelled(v) for v in value)


def _entries(
    found: Mapping[str, Scalar | list[Scalar]] | Mapping[str, str | list[str]],
    order: tuple[str, ...],
) -> tuple[Entry, ...]:
    """The keys in `order` that are there, each followed by its reversed form."""
    keys = (k for key in order for k in (key, REVERSED + key))
    return tuple(Entry(k, _items(found[k])) for k in keys if k in found)


def _text(content: esoterica.entry_content) -> Text:
    passages = content.passages
    return Text(
        keywords=_items(passages["keywords"]) if "keywords" in passages else (),
        rows=_entries(passages, ROWS),
        advice=_entries(passages, ADVICE),
        symbols=tuple(Entry(k, _items(s.text), s.label) for k, s in content.symbols.items()),
        divination=_entries(passages, DIVINATION),
        correspondences=_entries(content.correspondences, CORRESPONDENCES),
    )


def _source(found: esoterica.commentary, required: tuple[str, ...]) -> Source:
    m = found.metadata
    if m.redistribution.name != "full":
        raise PackageError(f"{found.path}: redistribution = {m.redistribution.name!r}")

    cards = {card.to_canonical(): _text(content) for card, content in found.cards.items()}
    for key in CANONICAL_CARDS:
        text = cards.get(key)
        has = set() if text is None else {e.key for e in text.rows}
        if text is not None and text.keywords:
            has.add("keywords")
        if missing := [r for r in required if r not in has]:
            raise PackageError(f"{found.path}: {key} has no {', '.join(missing)}")

    return Source(
        pattern=next((r.target for r in m.related if r.rel_name == "pattern"), ""),
        cards=cards,
        groups={group.to_key(): _text(entry.content) for group, entry in found.groups.items()},
    )


def read_commentaries(directory: Path) -> Commentaries:
    """Find both sources among a directory's .toml files, by their identifiers."""
    found: dict[str, esoterica.commentary] = {}
    for path in sorted(directory.glob("*.toml")):
        try:
            commentary = esoterica.load_commentary(path)
        except esoterica.commentary_error as e:
            raise PackageError(f"{path}: {e}") from e
        identifier = commentary.metadata.identifier or ""
        if identifier in found:
            raise PackageError(f"{path}: same identifier as {found[identifier].path}")
        found[identifier] = commentary

    for identifier in (MCELROY, WAITE):
        if identifier not in found:
            raise PackageError(f"{directory}: no {identifier}")

    return Commentaries(
        mcelroy=_source(found[MCELROY], ("keywords", "light", "shadow")),
        waite=_source(found[WAITE], ("text",)),
    )
