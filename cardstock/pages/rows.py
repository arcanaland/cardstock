"""The labelled rows in a page's sidebar."""

import re
from dataclasses import dataclass

from markupsafe import Markup

from cardstock.arcana import Card, Deck, Link, Rights
from cardstock.channels import Channel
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

# The strings for tuckbox's values of posted_by. Any other value has no row
POSTED_BY = {
    "publisher": "posted-by-publisher",
    "artist": "posted-by-artist",
    "creator": "posted-by-creator",
}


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


def watching(
    deck: Deck, copy: Content, playing: str | None, channel: Channel | None
) -> list[Row]:
    """Who posted the deck's flip-through, and a link to its card list.

    `channel` is the one that posted the video that plays, if we know it.
    """
    rows = []
    flip_throughs = [v for v in deck.videos if v.kind == "flip-through"]
    # The one that plays, or the first if none of them can
    shown = next(
        (v for v in flip_throughs if v.url == playing), next(iter(flip_throughs), None)
    )
    if shown is not None and shown.posted_by in POSTED_BY:
        who = copy.string(POSTED_BY[shown.posted_by])
        value = who if shown.url == playing else link(shown.url, who)
        official = shown.posted_by != "creator"
        if not official and shown.url == playing and channel is not None:
            value = link(channel.url, channel.handle)
        rows.append(Row(copy.string("flip-through"), value, official=official))

    card_list = _titled_link(deck.card_list)
    if card_list is not None:
        rows.append(Row(copy.string("card-list"), card_list))
    return rows
