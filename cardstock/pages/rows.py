"""The labelled rows in a page's sidebar."""

import re
from dataclasses import dataclass

from markupsafe import Markup

from cardstock.arcana import Card, Deck, Link, Rights
from cardstock.content import Content
from cardstock.formats import (
    SEATED_AT_8_AND_11,
    TRADITIONS,
    VARIANT_SUFFIX,
    host,
    long_date,
    numeral,
    tradition,
)

PRODUCT_IDS = {"isbn": "ISBN", "publisher_sku": "Publisher SKU"}

# The strings for tuckbox's values of card_list_source. Any other value has no row
CARD_LIST_SOURCES = {"flip-through": "flip-through", "packager-owned-copy": "personal-copy"}


@dataclass(frozen=True)
class Row:
    label: str | Markup
    value: str | Markup
    note: Markup | None = None  # what the label means, which opens from it
    official: bool = False  # from the deck's publisher or artist, which gets a check-mark


def oars_label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def link(url: str | None, text: str) -> Markup:
    if url is not None and re.match(r"https?:", url):
        return Markup('<a href="{}" rel="noopener">{}</a>').format(url, text)
    return Markup("{}").format(text)


def _titled_link(to: Link | None) -> Markup | None:
    return None if to is None else link(to.url, to.title or host(to.url))


def card_label(card: Card) -> Markup:
    """The card's name, or its number when it has none, and "(alt)" if its card shares it."""
    name = Markup("{}").format(card.name or card.number)
    if not card.alt:
        return name
    return name + Markup(' <span class="alt">{}</span>').format(VARIANT_SUFFIX)


def _card_links(cards: list[Card], on_page: bool) -> Markup:
    """The cards' names, each linked to its card if the page shows the cards."""
    if not on_page:
        return Markup(", ").join(card_label(c) for c in cards)
    linked = Markup('<a href="#{}">{}</a>')
    return Markup(", ").join(linked.format(c.key, card_label(c)) for c in cards)


def _tradition_note(pattern: str) -> Markup:
    """Each tradition's cards 8 and 11. The deck's own is marked."""
    lines = Markup("").join(
        Markup('<tr{}><th scope="row">{}</th><td>{}</td><td>{}</td></tr>').format(
            Markup(' aria-current="true"') if name == tradition(pattern) else "",
            name,
            *SEATED_AT_8_AND_11[key],
        )
        for key, name in TRADITIONS.items()
    )
    return Markup(
        '<table><thead><tr><td></td><th scope="col">{}</th>'
        '<th scope="col">{}</th></tr></thead><tbody>{}</tbody></table>'
    ).format(numeral("8"), numeral("11"), lines)


def details(deck: Deck, with_cards: bool = True, renamed: Markup | None = None) -> list[Row]:
    extras = [c for c in deck.cards if c.extra]
    variants = [v for c in deck.cards for v in c.variants]
    code = Markup("<code>{}</code>")
    size, aspect = deck.card_size_mm, deck.aspect_ratio
    rows: list[tuple[str, str | Markup | None]] = [
        ("Title", deck.name),
        ("Website", deck.homepage and link(deck.homepage, host(deck.homepage))),
        ("Artist", deck.artist and link(deck.artist_url, deck.artist)),
        ("Creator", deck.creator),
        ("Publisher", deck.publisher and link(deck.publisher_url, deck.publisher)),
        ("Published", long_date(deck.published_date)),
        ("Card size", None if size is None else f"{size[0]:g} × {size[1]:g} mm"),
        ("Aspect ratio", None if aspect is None else f"{aspect:g}"),
        ("Cards", str(deck.card_count)),
        ("Renamed", renamed),
        ("Extra cards" if len(extras) > 1 else "Extra card", _card_links(extras, with_cards)),
        (
            "Variants" if len(variants) > 1 else "Variant",
            _card_links(variants, with_cards),
        ),
        ("Tradition", None if deck.pattern is None else tradition(deck.pattern)),
        ("Pips", deck.pips and deck.pips.capitalize()),
        ("Language", Markup(", ").join(code.format(tag) for tag in deck.artwork_language)),
    ]
    notes = {}
    if deck.pattern is not None:
        notes["Tradition"] = _tradition_note(deck.pattern)
    return [Row(k, v, notes.get(k)) for k, v in rows if v is not None and v != ""]


def attribution(rights: Rights, with_art: bool, with_colors: bool = True) -> list[Row]:
    rows = []
    if rights.attribution is not None:
        rows.append(Row("Artwork", rights.attribution))

    if rights.copyright is not None:
        rows.append(Row("Copyright", rights.copyright))

    if with_art:
        if rights.license is not None:
            rows.append(Row("Licence", link(rights.rights_status, rights.license)))
    else:
        if rights.rights_status is not None:
            short = re.sub(r"/$", "", re.sub(r"^https?://", "", rights.rights_status))
            rows.append(Row("Rights", link(rights.rights_status, short)))
        if with_colors and rights.license is not None:
            rows.append(Row("Palettes", rights.license))

    return rows


def sources(deck: Deck, copy: Content, playing: str | None) -> list[Row]:
    """How the record was created"""

    def unless_playing(to: Link | None) -> Markup | None:
        return None if to is None or to.url == playing else _titled_link(to)

    rows = []
    source = CARD_LIST_SOURCES.get(deck.card_list_source or "")
    if source is not None:
        # A flip-through is the card_list link, or the official video if there's no such link
        official = (
            source == "flip-through"
            and deck.card_list is None
            and deck.official_video is not None
        )
        note = copy.string("card-list-source-note")
        rows.append(Row(copy.string("card-list-source"), copy.string(source), note, official))

    links = [
        ("official-video", unless_playing(deck.official_video)),
        ("card-list", unless_playing(deck.card_list)),
    ]
    return rows + [Row(copy.string(key), to) for key, to in links if to is not None]
