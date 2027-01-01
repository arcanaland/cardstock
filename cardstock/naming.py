"""What decks call their cards, next to the usual names. `rws` is the deck that has those."""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

from markupsafe import Markup

from cardstock.arcana import CANONICAL_CARDS, RANKS, SUITS, Card, Deck, Rank, Section, seat
from cardstock.formats import UNNAMED, VARIANT_SUFFIX, numeral

# The most lines a list of renamed cards has before its majors are only counted
RENAMED_LINES = 8

# The max names, suits or ranks for minors
SHOWN_NAMES = 5


@dataclass(frozen=True)
class NamedBy:
    """A deck that uses one of a card's other names."""

    url: str
    deck: str
    alt: bool  # only for a variant of the card


@dataclass(frozen=True)
class OtherName:
    name: str
    decks: tuple[NamedBy, ...]


@dataclass(frozen=True)
class PartName:
    """Another name for a minor's suit or rank."""

    name: str
    decks: int  # how many use it


@dataclass(frozen=True)
class Named:
    """What a deck calls a card, a suit or a rank."""

    name: str  # "" when the deck gives none
    standard: str | None  # the usual name, when the deck's is another
    numeral: str = ""
    url: str | None = None
    suffix: str = ""
    variant: bool = False  # another version of the card before it


@dataclass(frozen=True)
class Roster:
    """What a deck calls its cards, for a page that doesn't show them."""

    majors: tuple[Named, ...]
    minors: tuple[tuple[str, tuple[Named, ...]], ...]  # each row's string, and its names
    titled: tuple[tuple[str, tuple[Named, ...]], ...]  # each suit's minors with their own names


def _bare(name: str) -> str:
    """A card's name for comparing: no case, and no leading "The"."""
    return name.casefold().removeprefix("the ")


def _has_own_name(card: Card, rank: str, suit: str) -> bool:
    """Whether a minor is called more than its rank and suit, in the deck's words for them."""
    name = card.name.casefold()
    _, plain_suit, plain_rank = card.key.split(".")
    if name in ("", f"{plain_rank} of {plain_suit}"):
        return False
    return not (rank.casefold() in name and suit.casefold() in name)


def _seated(key: str, rws: Deck, decks: Iterable[Deck]) -> Iterator[tuple[Deck, Card]]:
    """The same card in each deck that has it, in the order of the decks' names."""
    for deck in sorted(decks, key=lambda d: d.name.casefold()):
        at = seat(key, rws.pattern, deck.pattern)
        card = next((c for c in deck.cards if c.key == at), None)
        if card is not None:
            yield deck, card


def other_names(
    key: str, rws: Deck, decks: Iterable[Deck], deck_url: Callable[[Deck], str]
) -> list[OtherName]:
    """What other decks call a card, with or without art. The most used names come first."""
    ours = _bare(next(c.name for c in rws.cards if c.key == key))
    found: dict[str, tuple[str, list[NamedBy]]] = {}
    for deck, card in _seated(key, rws, decks):
        for shown in (card, *card.variants):
            name = _bare(shown.name)
            if name in ("", ours):
                continue
            spelling, users = found.get(name, (shown.name, []))
            if spelling[0].islower():  # The Magus, if any deck writes it so
                spelling = shown.name
            if all(d.deck != deck.name for d in users):
                url = f"{deck_url(deck)}#{shown.key}"
                users.append(NamedBy(url, deck.name, shown is not card))
            found[name] = (spelling, users)
    names = [OtherName(spelling, tuple(users)) for spelling, users in found.values()]
    return sorted(names, key=lambda n: (all(d.alt for d in n.decks), -len(n.decks)))


def _groups(key: str, deck: Deck) -> tuple[Rank, Section]:
    """A minor's rank and suit in a deck that has the card."""
    _, suit, rank = key.split(".")
    return (
        next(r for r in deck.ranks if r.key == rank),
        next(s for s in deck.sections if s.key == suit),
    )


def whole_names(
    key: str, rws: Deck, decks: Iterable[Deck], others: Iterable[OtherName]
) -> list[OtherName]:
    """A minor's other names that aren't a suit and a rank, such as Dominion. Only a few."""
    own = set()
    for deck, card in _seated(key, rws, decks):
        rank, suit = _groups(key, deck)
        for shown in (card, *card.variants):
            if _has_own_name(shown, rank.title, suit.title or suit.key):
                own.add(_bare(shown.name))
    return [n for n in others if _bare(n.name) in own][:SHOWN_NAMES]


def name_parts(
    key: str, rws: Deck, decks: Iterable[Deck]
) -> list[tuple[str, tuple[PartName, ...]]]:
    """What other decks call a minor's rank, then its suit, the most used names first.

    Each row is a string's key and its names. Empty rows are left out.
    """
    # Each row's names, by how they compare: the spelling and the decks
    rows: dict[str, dict[str, tuple[str, set[str]]]] = {"names-rank": {}, "names-suit": {}}
    for deck, _ in _seated(key, rws, decks):
        for row, group in zip(rows, _groups(key, deck), strict=True):
            if group.title is not None and group.canonical_title is not None:
                _, users = rows[row].setdefault(_bare(group.title), (group.title, set()))
                users.add(deck.name)

    out = []
    for row, found in rows.items():
        names = [PartName(name, len(users)) for name, users in found.values()]
        names.sort(key=lambda n: (-n.decks, n.name.casefold()))
        if names:
            out.append((row, tuple(names[:SHOWN_NAMES])))
    return out


def major(card: Card, deck: Deck, rws: Deck | None, url: str | None) -> Named:
    """A major's name in a deck, or a variant's, and the usual one if that's different.

    An unnamed card has the usual name alone, or says that it's unnamed if there isn't one.
    """
    key = card.key.split(":")[0]
    usual = {c.key: c.name for c in rws.cards} if rws is not None else {}
    at = None
    if rws is not None and key in CANONICAL_CARDS:
        at = seat(key, deck.pattern, rws.pattern)
    name, standard = card.name, usual.get(at or "")
    if standard is not None and at != key and name == usual[key]:
        name = ""  # the record has no name, and libarcana's is for another tradition
    if standard is not None and _bare(name) == _bare(standard):
        standard = None
    suffix = UNNAMED if card.unnamed and standard is None else ""
    return Named(name, standard, numeral(card.number), url, suffix)


def same_tradition(deck: Deck, rws: Deck | None) -> bool:
    """Whether an unusual name is a renamed card, and not just another tradition's."""
    return rws is not None and deck.pattern == rws.pattern


def _renamed(majors: list[Named], others: list[Named]) -> Markup | None:
    """The new names, one per line, each with the usual one. A major has its numeral first."""
    if not majors and not others:
        return None
    lines = []
    if len(majors) + len(others) > RENAMED_LINES and len(majors) > 1:
        lines.append(Markup("{} majors").format(len(majors)))
        majors = []
    for n in (*majors, *others):
        name = Markup("{}").format(n.name)
        if n.url is not None:
            name = Markup('<a href="{}">{}</a>').format(n.url, name)
        if n.numeral:
            name = Markup('<span class="num">{}</span> ').format(n.numeral) + name
        lines.append(name + Markup(' <span class="canon">({})</span>').format(n.standard))
    items = Markup("").join(Markup("<li>{}</li>").format(line) for line in lines)
    return Markup('<ul class="lines">{}</ul>').format(items)


def renames(deck: Deck, rws: Deck | None, on_page: bool) -> Markup | None:
    """The majors, suits and ranks a deck renames, linked if the page shows the cards."""
    if not same_tradition(deck, rws):
        return None

    def link(key: str) -> str | None:
        return f"#{key}" if on_page else None

    majors = [
        major(c, deck, rws, link(c.key))
        for c in deck.cards
        if c.key.startswith("major_arcana.")
    ]
    suits = [
        Named(s.title or "", s.canonical_title, url=link(s.key))
        for s in deck.sections
        if s.key in SUITS
    ]
    ranks = [Named(r.title, r.canonical_title) for r in deck.ranks]
    return _renamed(
        [n for n in majors if n.name and n.standard is not None],
        [n for n in (*suits, *ranks) if n.standard is not None],
    )


def _with_variants(
    card: Card, deck: Deck, rws: Deck | None, url: str | None
) -> Iterator[Named]:
    """A major, then its variants, which leave its number and its usual name to it."""
    yield major(card, deck, rws, url)
    for v in card.variants:
        suffix = UNNAMED if v.unnamed else VARIANT_SUFFIX if v.alt else ""
        yield Named(v.name, None, url=url, suffix=suffix, variant=True)


def roster(deck: Deck, rws: Deck | None, urls: Mapping[str, str]) -> Roster:
    """Every name a deck gives, each major and named minor linked to its page in `urls`."""
    suits = [s for s in deck.sections if s.key != "major_arcana"]
    pips = [r for r in deck.ranks if r.key in RANKS[:10]]
    courts = [r for r in deck.ranks if r.key in RANKS[10:]]
    extras = [r for r in deck.ranks if r.key not in RANKS]
    minors = [("suits", suits), ("courts", courts)]
    if any(r.canonical_title for r in pips):
        minors.append(("pips", pips))
    minors.append(("extra-rank", extras))

    ranks = {r.key: r.title for r in deck.ranks}
    titled = []
    for s in suits:
        suit = s.title or s.key.capitalize()
        named = [(c, ranks[c.key.rsplit(".", 1)[1]]) for c in s.cards]
        own = tuple(
            Named(c.name, rank, url=urls.get(c.key))
            for c, rank in named
            if _has_own_name(c, rank, suit)
        )
        if own:
            titled.append((suit, own))

    return Roster(
        tuple(
            named
            for s in deck.sections
            if s.key == "major_arcana"
            for c in s.cards
            for named in _with_variants(c, deck, rws, urls.get(c.key))
        ),
        tuple(
            (
                key,
                tuple(Named(g.title or g.key.capitalize(), g.canonical_title) for g in groups),
            )
            for key, groups in minors
            if groups
        ),
        tuple(titled),
    )
