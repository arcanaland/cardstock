"""What decks call their cards, next to the usual names. `rws` is the deck that has those."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from markupsafe import Markup

from cardstock.arcana import CANONICAL_CARDS, RANKS, SUITS, Card, Deck, seat
from cardstock.formats import UNNAMED, numeral

# The most lines a list of renamed cards has before its majors are only counted
RENAMED_LINES = 8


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
class Named:
    """What a deck calls a card, a suit or a rank."""

    name: str  # "" when the deck gives none
    standard: str | None  # the usual name, when the deck's is another
    numeral: str = ""
    url: str | None = None
    suffix: str = ""


@dataclass(frozen=True)
class Roster:
    """What a deck calls its cards, for a page that doesn't show them."""

    majors: tuple[Named, ...]
    minors: tuple[tuple[str, tuple[Named, ...]], ...]  # each row's string, and its names
    titled: tuple[tuple[str, tuple[Named, ...]], ...]  # each suit's minors with their own names


def _suit_name(key: str, deck: Deck) -> str:
    """A minor's plain name in a deck, such as Ace of Honey Pots. "" for a major."""
    arcana, _, rest = key.partition(".")
    if arcana == "major_arcana":
        return ""
    suit, rank = rest.split(".")
    title = next((s.title for s in deck.sections if s.key == suit), None)
    return f"{rank} of {title or suit}"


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


def other_names(
    key: str, rws: Deck, decks: Iterable[Deck], deck_url: Callable[[Deck], str]
) -> list[OtherName]:
    """What other decks call a card, with or without art. The most used names come first."""
    ours = _bare(next(c.name for c in rws.cards if c.key == key))
    found: dict[str, tuple[str, list[NamedBy]]] = {}
    for deck in sorted(decks, key=lambda d: d.name.casefold()):
        at = seat(key, rws.pattern, deck.pattern)
        card = next((c for c in deck.cards if c.key == at), None)
        if card is None:
            continue
        for shown in (card, *card.variants):
            name = _bare(shown.name)
            if name in ("", ours, _bare(_suit_name(card.key, deck))):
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


def major(card: Card, deck: Deck, rws: Deck | None, url: str | None) -> Named:
    """A major's name in a deck, or a variant's, and the usual one if that's different."""
    if card.unnamed:
        return Named("", None, numeral(card.number), url, UNNAMED)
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
    return Named(name, standard, numeral(card.number), url)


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
        [n for n in majors if n.standard is not None],
        [n for n in (*suits, *ranks) if n.standard is not None],
    )


def roster(deck: Deck, rws: Deck | None, urls: Mapping[str, str]) -> Roster:
    """Every name a deck gives, each major and named minor linked to its page in `urls`."""
    suits = [s for s in deck.sections if s.key != "major_arcana"]
    pips = [r for r in deck.ranks if r.key in RANKS[:10]]
    courts = [r for r in deck.ranks if r not in pips]
    minors = [("suits", suits), ("courts", courts)]
    if any(r.canonical_title for r in pips):
        minors.append(("pips", pips))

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
            major(c, deck, rws, urls.get(c.key))
            for s in deck.sections
            if s.key == "major_arcana"
            for c in s.cards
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
