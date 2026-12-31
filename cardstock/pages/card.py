"""A card's page: what the commentaries say of it, and the same card in other decks."""

from dataclasses import dataclass, replace

from markupsafe import Markup

from cardstock.arcana import CANONICAL_CARDS, SUITS, Deck, seat
from cardstock.color import gradient
from cardstock.formats import VARIANT_SUFFIX
from cardstock.materials import CardPages, Materials
from cardstock.naming import name_parts, other_names, whole_names
from cardstock.pages.rows import attribution
from cardstock.tiles import DEFAULT_ASPECT, Tile, tile
from cardstock.urls import SITE, card_url


@dataclass(frozen=True)
class CardLink:
    url: str
    name: str


@dataclass(frozen=True)
class OtherDeck:
    """A card in another deck, on the card's page."""

    url: str
    deck: str
    tile: Tile
    aspect: float
    credit: str | None  # for the art
    note: Markup | None  # why its number isn't the page's, when it isn't


def _other_decks(materials: Materials, key: str, rws: Deck) -> list[OtherDeck]:
    """The same card in every other deck with art."""
    out = []
    for deck in sorted(materials.export.decks, key=lambda d: d.name.casefold()):
        art = materials.joined.art.get(deck.uuid)
        if art is None or deck.uuid == rws.uuid:
            continue
        at = seat(key, rws.pattern, deck.pattern)
        card = next((c for c in deck.cards if c.key == at), None)
        if card is None:
            continue
        shown = tile(card, art)
        if shown.small is None:
            continue
        note = None
        if at != key:
            note = materials.reseated(
                next(c for c in rws.cards if c.key == key), rws, card, deck
            )
        out.append(
            OtherDeck(
                url=f"{materials.deck_url(deck)}#{card.key}",
                deck=deck.name,
                tile=shown,
                aspect=deck.aspect_ratio or DEFAULT_ASPECT,
                credit=art.rights.attribution,
                note=note,
            )
        )
    return out


def context(materials: Materials, card_pages: CardPages, key: str) -> dict[str, object]:
    rws, commentaries = card_pages.deck, card_pages.commentaries
    names = {c.key: c.name for c in rws.cards}
    section = next(s for s in rws.sections if any(c.key == key for c in s.cards))
    art = materials.joined.art.get(rws.uuid)
    mcelroy, waite = commentaries.mcelroy, commentaries.waite

    def link(other: str) -> CardLink:
        return CardLink(card_url(other), names[other])

    at = CANONICAL_CARDS.index(key)
    rank = key.rsplit(".", 1)[1]
    same_rank = [
        link(f"minor_arcana.{suit}.{rank}")
        for suit in SUITS
        if section.key in SUITS and suit != section.key
    ]
    text = mcelroy.cards[key]
    # The deck's own page has the copyright line too
    rights = replace(art.rights, copyright=None) if art else None
    credit = attribution(rights, True) if rights else []
    decks = materials.export.decks
    other = other_names(key, rws, decks, materials.deck_url)
    shown = tile(next(c for c in rws.cards if c.key == key), art)

    return {
        "current": "meanings",
        "title": names[key],
        "page_title": materials.copy.label("card-page-title").format(card=names[key]),
        "og_type": "article",
        "summary": ", ".join(text.keywords),
        "image": f"{SITE}{shown.large}" if shown.large is not None else None,
        "tile": shown,
        "size": art.large_size(key) if art and shown.large is not None else None,
        "placeholder": gradient(list(shown.bands), "180deg") if shown.bands else None,
        "aspect": rws.aspect_ratio or DEFAULT_ASPECT,
        "attribution": credit,
        "section": section,
        "section_url": f"{materials.deck_url(rws)}#{section.key}",
        "text": text,
        "groups": mcelroy.groups_of(key),
        "waite": waite.cards[key],
        "waite_groups": waite.groups_of(key),
        "prev": link(CANONICAL_CARDS[at - 1]) if at else None,
        "next": link(CANONICAL_CARDS[at + 1]) if at + 1 < len(CANONICAL_CARDS) else None,
        "same_rank": same_rank,
        "names": other,
        "names_decks": len({d.deck for n in other for d in n.decks}),
        "whole_names": whole_names(key, rws, decks, other) if section.key in SUITS else other,
        "name_parts": name_parts(key, rws, decks) if section.key in SUITS else None,
        "others": _other_decks(materials, key, rws),
        "variant_suffix": VARIANT_SUFFIX,
    }
