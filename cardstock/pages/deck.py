"""A deck's page."""

import re
from dataclasses import dataclass, replace
from urllib.parse import parse_qs, urlsplit

from markupsafe import Markup

from cardstock.arcana import Card, Deck, seat
from cardstock.art import Art
from cardstock.color import gradient
from cardstock.commentary import Text
from cardstock.content import description
from cardstock.formats import host
from cardstock.materials import Materials
from cardstock.naming import major, renames, roster, same_tradition
from cardstock.pages.rows import (
    PRODUCT_IDS,
    Row,
    attribution,
    card_label,
    details,
    oars_label,
    sources,
)
from cardstock.record import FILE, highlight
from cardstock.tiles import DEFAULT_ASPECT, Tile, bands, tile, with_variants
from cardstock.urls import SITE, card_url, record_url

YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com"}


@dataclass(frozen=True)
class Meaning:
    """What the lightbox shows beside a card."""

    key: str
    url: str
    text: Text
    note: Markup | None  # where the text is from, when that's another card's id


@dataclass(frozen=True)
class Video:
    """What a deck's page plays."""

    youtube_id: str
    url: str  # the record's link to it
    credit: Markup | None = None  # for one that isn't from the deck's publisher or artist


@dataclass(frozen=True)
class Strip:
    """A section's colors, on the list of a deck's names."""

    key: str
    background: str


def youtube_id(url: str) -> str | None:
    """The ID in a link to a YouTube video, or None for any other link."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        return None
    found = ""
    if parts.hostname == "youtu.be":
        found = parts.path.removeprefix("/")
    elif parts.hostname in YOUTUBE and parts.path == "/watch":
        found = parse_qs(parts.query).get("v", [""])[0]
    return found if re.fullmatch(r"[A-Za-z0-9_-]{11}", found) else None


def _meanings(materials: Materials, deck: Deck) -> list[Meaning]:
    """The text for each of a deck's cards, for its lightbox."""
    if materials.card_pages is None:
        return []
    rws = materials.card_pages.deck
    source = materials.card_pages.commentaries.mcelroy
    written_for = {c.key: c for c in rws.cards}
    out = []
    for card in deck.cards:
        if card.key not in source.cards:  # a card beyond the 78
            continue
        written_at = seat(card.key, deck.pattern, source.pattern)
        if written_at is None:
            continue
        note = None
        if written_at != card.key:
            note = materials.reseated(written_for[written_at], rws, card, deck)
        out.append(Meaning(card.key, card_url(written_at), source.cards[written_at], note))
    return out


def _tile(card: Card, deck: Deck, rws: Deck | None, art: Art | None) -> Tile:
    """A card on its deck's page. A renamed major has its usual name too."""
    shown = tile(card, art)
    # A suit's heading has its usual name
    if not same_tradition(deck, rws) or not card.key.startswith("major_arcana."):
        return shown
    # An (alt) comes right after its card, which has the usual name already
    if shown.suffix:
        return shown
    return replace(shown, usual=major(card, deck, rws, None).standard or "")


def _video(materials: Materials, deck: Deck) -> Video | None:
    """The official video, or else a creator's. A deck whose art is shown plays neither."""
    if deck.uuid in materials.joined.art:
        return None
    official, creators = deck.official_video, deck.card_list
    if official is not None and (found := youtube_id(official.url)) is not None:
        return Video(found, official.url)
    if creators is not None and (found := youtube_id(creators.url)) is not None:
        return Video(found, creators.url, materials.copy.string("creator-video-credit"))
    return None


def context(materials: Materials, deck: Deck) -> dict[str, object]:
    art = materials.joined.art.get(deck.uuid)
    with_cards = art is not None or deck.has_colors
    strips = []
    if art is None and deck.has_colors:
        strips = [Strip(s.key, gradient(bands(s.cards))) for s in deck.sections]
    card_urls = materials.card_urls(deck)
    video = _video(materials, deck)
    sections = [
        (
            s,
            gradient(bands(s.cards)),
            [_tile(c, deck, materials.rws, art) for c in with_variants(s.cards)],
        )
        for s in deck.sections
    ]
    backs = [tile(c, art) for c in deck.backs]
    tiles = [t for _, _, section in sections for t in section] + backs
    rated = [c for c in with_variants(deck.cards) if c.rating]
    rights = art.rights if art else deck.rights
    permalink = f"{SITE}/id/{deck.uuid}"
    release = materials.export.release
    image = next((t.large for t in tiles if t.large is not None), None)
    is_rws = deck.uuid == materials.curated.card_pages
    summary = materials.copy.label("rider-waite-smith-description") if is_rws else None

    return {
        "current": "meanings" if materials.card_pages and is_rws else "index",
        "title": deck.name,
        "summary": summary,
        "image": None if image is None else f"{SITE}{image}",
        "deck": deck,
        "ids": materials.deck_ids(deck),
        "description": description(deck.description or ""),
        "aspect": deck.aspect_ratio or DEFAULT_ASPECT,
        "with_cards": with_cards,
        "roster": None if art is not None else roster(deck, materials.rws, card_urls),
        "major_strip": next((s for s in strips if s.key == "major_arcana"), None),
        # In the order of the roster's suits
        "suit_strips": [s for s in strips if s.key != "major_arcana"],
        "switchable": bool(strips),
        "video": video,
        "row": gradient(bands(deck.cards)),
        "sections": sections,
        "backs": backs,
        "art": art,
        "download": art.download if art else None,
        "buy_host": None if deck.buy is None else host(deck.buy),
        "details": details(deck, with_cards, renames(deck, materials.rws, with_cards))
        + sources(deck, materials.copy, None if video is None else video.url, art is not None),
        "rating": [Row(oars_label(k), v) for k, v in deck.rating],
        "rated": [
            (
                c.key,
                card_label(c),
                ", ".join(f"{oars_label(k).lower()} {v}" for k, v in c.rating),
            )
            for c in rated
        ],
        "attribution": attribution(rights, art is not None, deck.has_colors),
        "permalink": permalink,
        "permalink_path": f"/id/{deck.uuid}/",
        "permalink_short": f"/id/{deck.uuid[:8]}…",
        "product_ids": [Row(PRODUCT_IDS.get(k, k.upper()), v) for k, v in deck.product_ids],
        "record": highlight(deck.toml, {t.key for t in tiles} if with_cards else ()),
        "record_path": f"{materials.deck_url(deck)}{FILE}",
        "record_url": None if release is None else record_url(release, deck.uuid),
        "lightbox": any(t.small or t.bands for t in tiles),
        "lightbox_meta": rights.attribution,
        "meanings": _meanings(materials, deck),
        "card_urls": card_urls,
    }
