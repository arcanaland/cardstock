"""Render into a static site."""

import re
import shutil
from calendar import month_name
from collections.abc import Iterable
from dataclasses import dataclass, replace
from importlib.resources import files
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape
from markupsafe import Markup, escape

from cardstock import thumbnails
from cardstock.arcana import CANONICAL_CARDS, RANKS, SUITS, Card, Deck, Link, Rights, seat
from cardstock.art import ASSETS, IMAGE_SUFFIXES, Art, Join
from cardstock.color import Band, compress, gradient, pooled
from cardstock.commentary import REVERSED, Commentaries, Text
from cardstock.content import Content, description
from cardstock.curated import Curated, is_youtube_id
from cardstock.inputs import Export

SITE = "https://decks.arcana.land"
NOT_FOUND = "404.html"
RELEASES = "https://github.com/arcanaland/tuckbox/releases/download"

# The shared look
LOOK_CSS = ("fonts.css", "tokens.css", "footer.css", "swirl.css")
SWIRL_JS = "swirl.js"
DEFAULT_ASPECT = 0.58

# Icons from Lucide (lucide.dev).
ICONS = files("cardstock") / "static" / "icons" / "lucide"

PROSE = (("about", "/about/", "About"), ("submit", "/submit/", "Submit"))
TRADITIONS = {
    "rider-waite-smith": "Waite-Smith",
    "thoth": "Thoth",
    "tarot-de-marseille": "Marseille",
}
NO_TRADITION = "Not recorded"
YOUTUBE = {"youtube.com", "www.youtube.com", "m.youtube.com"}
PRODUCT_IDS = {"isbn": "ISBN", "publisher_sku": "Publisher SKU"}
ROMAN_TENS = ("", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC")
ROMAN_ONES = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")

# Follows the name of a variant that has the same name as its card
VARIANT_SUFFIX = "(alt)"

# In place of the name of a card that has none by design, such as the Marseille XIII
UNNAMED = "(unnamed)"

# The most lines a list of renamed cards has before its majors are only counted
RENAMED_LINES = 8

# The index's fanned cards: the Fool left, the World right, the Magician in front (last, on top)
FAN = (("l", "major_arcana.00"), ("r", "major_arcana.21"), ("m", "major_arcana.01"))

# The most stripes in a palette in the index's table (120px wide)
ROW_STRIPES = 40


def icon(name: str, size: int) -> Markup:
    """A Lucide icon as inline SVG."""
    svg = (ICONS / f"{name}.svg").read_text().strip()
    return Markup(
        svg.replace("<svg ", f'<svg width="{size}" height="{size}" aria-hidden="true" ', 1)
    )


class Look:
    """The look every Arcana Land site shares."""

    def __init__(self, directory: Path | None) -> None:
        self.directory = directory
        footer = directory / "footer.html" if directory is not None else None
        self.footer = (
            Markup(footer.read_text()) if footer is not None and footer.is_file() else ""
        )
        self.css = tuple(
            name for name in LOOK_CSS if directory is not None and (directory / name).is_file()
        )
        self.swirl = (
            directory is not None
            and "swirl.css" in self.css
            and (directory / SWIRL_JS).is_file()
        )

    def copy_into(self, assets: Path) -> None:
        """The stylesheets this site links, the fonts they load, and the swirl; nothing else."""
        if self.directory is None:
            return

        (assets / "look").mkdir(parents=True)

        for name in self.css:
            shutil.copy2(self.directory / name, assets / "look" / name)

        if self.swirl:
            shutil.copy2(self.directory / SWIRL_JS, assets / "look" / SWIRL_JS)

        if (self.directory / "fonts").is_dir():
            shutil.copytree(self.directory / "fonts", assets / "look" / "fonts")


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


@dataclass(frozen=True)
class Row:
    label: str | Markup
    value: str | Markup


@dataclass(frozen=True)
class Item:
    """One deck on the index."""

    deck: Deck
    url: str
    year: str | None
    tradition: str
    gradient: str | None  # None for a deck without palettes
    art: Art | None
    fan: tuple[tuple[str, Tile], ...]


@dataclass(frozen=True)
class CardLink:
    url: str
    name: str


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
class OtherDeck:
    """A card in another deck, on the card's page."""

    url: str
    deck: str
    tile: Tile
    aspect: float
    credit: str | None  # for the art
    note: Markup | None  # why its number isn't the page's, when it isn't


@dataclass(frozen=True)
class Meaning:
    """What the lightbox shows beside a card."""

    key: str
    url: str
    text: Text
    note: Markup | None  # where the text is from, when that's another card's id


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


@dataclass(frozen=True)
class Video:
    """What a deck's page plays."""

    youtube_id: str
    credit: Markup | None = None  # for one that isn't from the deck's publisher or artist


def card_url(key: str) -> str:
    """major_arcana.00 -> /major/00/"""
    arcana, _, rest = key.partition("_arcana.")
    return f"/{arcana}/{rest.replace('.', '/')}/"


def canonical_url(path: str) -> str:
    """The address of a page's file: /major/00/index.html -> https://.../major/00/"""
    return f"{SITE}/{path.lstrip('/').removesuffix('index.html')}"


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


def numeral(number: str) -> str:
    if not re.fullmatch(r"[0-9]{1,2}", number):
        return number
    tens, ones = divmod(int(number), 10)
    return ROMAN_TENS[tens] + ROMAN_ONES[ones] or "0"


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


def year(date: str | None) -> str | None:
    m = re.match(r"\d{4}", date or "")
    return m.group(0) if m else None


def long_date(date: str | None) -> str | None:
    """1909-12 as December 1909 and 2023-12-01 as December 1, 2023. A year stays as it is."""
    m = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])(?:-(\d{2}))?", date or "")
    if m is None:
        return date
    month = month_name[int(m[2])]
    return f"{month} {int(m[3])}, {m[1]}" if m[3] else f"{month} {m[1]}"


def tradition(pattern: str | None) -> str:
    key = (pattern or "").rsplit("/", 1)[-1]
    return TRADITIONS.get(key, key) if key else NO_TRADITION


def oars_label(key: str) -> str:
    return key.replace("_", " ").capitalize()


def _link(url: str | None, text: str) -> Markup:
    if url is not None and re.match(r"https?:", url):
        return Markup('<a href="{}" rel="noopener">{}</a>').format(url, text)
    return Markup("{}").format(text)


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
    return found if is_youtube_id(found) else None


def _titled_link(link: Link | None) -> Markup | None:
    return None if link is None else _link(link.url, link.title or host(link.url))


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
    link = Markup('<a href="#{}">{}</a>')
    return Markup(", ").join(link.format(c.key, card_label(c)) for c in cards)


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


def details(deck: Deck, with_cards: bool = True, renamed: Markup | None = None) -> list[Row]:
    extras = [c for c in deck.cards if c.extra]
    variants = [v for c in deck.cards for v in c.variants]
    code = Markup("<code>{}</code>")
    size, aspect = deck.card_size_mm, deck.aspect_ratio
    rows: list[tuple[str, str | Markup | None]] = [
        ("Title", deck.name),
        ("Website", deck.homepage and _link(deck.homepage, host(deck.homepage))),
        ("Artist", deck.artist and _link(deck.artist_url, deck.artist)),
        ("Creator", deck.creator),
        ("Publisher", deck.publisher and _link(deck.publisher_url, deck.publisher)),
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
        ("Language", Markup(", ").join(code.format(tag) for tag in deck.artwork_language)),
    ]
    return [Row(k, v) for k, v in rows if v is not None and v != ""]


def attribution(rights: Rights, with_art: bool, with_colors: bool = True) -> list[Row]:
    rows = []
    if rights.attribution is not None:
        rows.append(Row("Artwork", rights.attribution))

    if rights.copyright is not None:
        rows.append(Row("Copyright", rights.copyright))

    if with_art:
        if rights.license is not None:
            rows.append(Row("Licence", _link(rights.rights_status, rights.license)))
    else:
        if rights.rights_status is not None:
            short = re.sub(r"/$", "", re.sub(r"^https?://", "", rights.rights_status))
            rows.append(Row("Rights", _link(rights.rights_status, short)))
        if with_colors and rights.license is not None:
            rows.append(Row("Palettes", rights.license))

    return rows


def release_url(tag: str) -> str:
    """The whole database, as released."""
    return f"{RELEASES}/{tag}/tuckbox-{tag}.tar.gz"


def host(url: str) -> str:
    return re.sub(r"^www\.", "", urlsplit(url).hostname or url)


class SiteError(Exception):
    """A site that can't be served."""


class Site:
    def __init__(
        self,
        export: Export,
        joined: Join,
        copy: Content,
        look: Look,
        curated: Curated,
        commentaries: Commentaries | None = None,
    ) -> None:
        self.export = export
        self.joined = joined
        self.copy = copy
        self.look = look
        self.curated = curated
        self.commentaries = commentaries
        self.rws = next((d for d in export.decks if d.uuid == curated.card_pages), None)
        if commentaries is not None:
            if self.rws is None:
                raise SiteError(f"no deck {curated.card_pages}, which the card pages show")
            if gone := set(CANONICAL_CARDS) - {c.key for c in self.rws.cards}:
                raise SiteError(f"{self.rws.name} has no {', '.join(sorted(gone))}")
        # page -> the keys and files whose placeholders it shows, as of the last write
        self.unwritten: dict[str, list[str]] = {}
        self.env = Environment(
            loader=PackageLoader("cardstock"),
            autoescape=select_autoescape(),
            undefined=StrictUndefined,
            trim_blocks=True,
            lstrip_blocks=True,
        )
        self.common: dict[str, object] = {
            "assets": ASSETS,
            "nav": self._nav(),
            "footer": look.footer,
            "look_css": look.css,
            "swirl": look.swirl,
            "copy": copy,
            "icon": icon,
            "label": self.label,
        }

    def _nav(self) -> list[tuple[str, str, str]]:
        meanings = []
        if self.commentaries is not None and self.rws is not None:
            label = self.copy.label("nav-meanings")
            meanings = [("meanings", self.deck_url(self.rws), label)]
        return [("index", "/", "Decks"), *meanings, *PROSE]

    def label(self, key: str) -> str:
        """An entry's label. A reversed one without its own is made from its upright's."""
        if key.startswith(REVERSED) and not self.copy.has(key):
            upright = self.copy.label(key.removeprefix(REVERSED))
            return self.copy.label("reversed_label").format(label=upright)
        return self.copy.label(key)

    def deck_url(self, deck: Deck) -> str:
        """A deck's page: /<name>/, or its permanent path when the export has no names."""
        names = self.export.names
        return f"/id/{deck.uuid}/" if names is None else f"/{names.decks[deck.uuid]}/"

    def write(self, out: Path, cache: Path | None = None) -> list[Path]:
        """Write the site. Thumbnails are kept in `cache`, if given, for the next build."""
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        self.unwritten = {}
        pages = [
            self._page(out, "index.html", "index.html", **self.index()),
            self._page(
                out,
                NOT_FOUND,
                "404.html",
                current=None,
                title=self.copy.label("not-found-heading"),
            ),
        ]

        for deck in self.export.decks:
            pages.append(
                self._page(
                    out, f"{self.deck_url(deck)}index.html", "deck.html", **self.deck(deck)
                )
            )

        if self.commentaries is not None and self.rws is not None:
            for key in CANONICAL_CARDS:
                context = self.card(key, self.rws, self.commentaries)
                pages.append(
                    self._page(out, f"{card_url(key)}index.html", "card.html", **context)
                )

        slots = {"database-download": self.database_download()}

        for name in ("about", "submit"):
            prose = self.copy.page(name, slots)
            label = next(label for key, _, label in PROSE if key == name)
            pages.append(
                self._page(
                    out,
                    f"{name}/index.html",
                    "prose.html",
                    current=name,
                    title=prose.title or label,
                    html=prose.html,
                    summary=self.copy.label("about-description") if name == "about" else None,
                )
            )

        assets = out / ASSETS.lstrip("/")
        shutil.copytree(Path(str(files("cardstock") / "static")), assets / "static")
        self.look.copy_into(assets)

        for art in self.joined.art.values():
            shutil.copytree(
                art.root,
                assets / "art" / art.slug / art.root.name,
                ignore=lambda d, names: [
                    n
                    for n in names
                    if not (Path(d, n).is_dir() or Path(n).suffix.lower() in IMAGE_SUFFIXES)
                ],
                dirs_exist_ok=True,
            )

        thumbnails.write(
            {
                out / url.lstrip("/"): source
                for art in self.joined.art.values()
                for url, source in art.thumbnails.items()
            },
            cache,
        )
        self._write_redirects(out)
        self._write_sitemap(out, pages)

        return pages

    def _write_sitemap(self, out: Path, pages: list[Path]) -> None:
        """The canonical URL of every page but the 404."""
        paths = [p.relative_to(out).as_posix() for p in pages]
        urls = [canonical_url(path) for path in paths if path != NOT_FOUND]
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{escape(url)}</loc></url>\n" for url in urls)
            + "</urlset>\n"
        )

    def _write_redirects(self, out: Path) -> None:
        """The host's redirects file, once no deck can take a directory the site uses."""
        names = self.export.names
        if names is None:
            return

        ours = {p.name for p in out.iterdir() if p.is_dir()} - set(names.decks.values())
        ours.discard(ASSETS.lstrip("/"))
        if loose := sorted(ours - names.reserved):
            raise SiteError(f"names.json doesn't reserve {', '.join(loose)}")

        lines = [f"{path} {page} 301\n" for path, page in names.redirects().items()]
        if self.commentaries is not None and self.rws is not None:
            # A card's path, cut short. Not permanent, as these could be pages one day
            page = self.deck_url(self.rws)
            short = ("/major", "/minor", *(f"/minor/{suit}" for suit in SUITS))
            lines += [f"{path} {page} 302\n" for path in short]
        (out / "_redirects").write_text("".join(lines))

    def _page(self, out: Path, path: str, template: str, **context: object) -> Path:
        target = out / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        head = {
            "canonical": None if path == NOT_FOUND else canonical_url(path),
            "page_title": None,  # when <title> isn't just the page's title
            "og_type": "website",
            "summary": None,
            "image": None,
        }
        html = self.env.get_template(template).render(self.common | head | context)
        target.write_text(html)
        if unwritten := self.copy.take_unwritten():
            self.unwritten[path.lstrip("/")] = unwritten
        return target

    def database_download(self) -> Markup:
        """A button for the release this site is built from; nothing for any other build."""
        release = self.export.release
        if release is None:
            return Markup("")
        template = self.env.get_template("database-download.html")
        return Markup(
            template.render(
                **self.common,
                release_url=release_url(release),
                size=self.export.archive_bytes,
            )
        )

    def item(self, deck: Deck) -> Item:
        art = self.joined.art.get(deck.uuid)
        row = compress(bands(deck.cards), ROW_STRIPES)
        by_key = {c.key: c for c in deck.cards}
        fan = tuple((cls, tile(by_key[k], art)) for cls, k in FAN if k in by_key)
        return Item(
            deck,
            self.deck_url(deck),
            year(deck.published_date),
            tradition(deck.pattern),
            gradient(row) if row else None,
            art,
            fan,
        )

    def index(self) -> dict[str, object]:
        items = [self.item(d) for d in self.export.decks]
        by_uuid = {it.deck.uuid: it for it in items}
        gallery = [by_uuid[uuid] for uuid in self.curated.featured if uuid in by_uuid]

        rest = sorted(
            (it for it in items if it.deck.uuid not in self.curated.featured),
            key=lambda it: it.deck.name.casefold(),
        )

        groups = (
            ("index-group-art", [it for it in rest if it.art]),
            ("index-group-palette", [it for it in rest if not it.art and it.deck.has_colors]),
            (
                "index-group-metadata",
                [it for it in rest if not it.art and not it.deck.has_colors],
            ),
        )

        return {
            "current": "index",
            "title": None,
            "summary": self.copy.label("home-description"),
            "gallery": gallery,
            "rest": rest,
            "groups": [(key, group) for key, group in groups if group],
        }

    def _pattern(self, identifier: str | None) -> str:
        key = f"pattern.{identifier}"
        return self.copy.label(key) if self.copy.has(key) else identifier or ""

    def _reseated(self, card: Card, rws: Deck, other: Card, deck: Deck) -> Markup:
        """Why a card's number in a deck isn't its number in the deck the pages show."""
        return self.copy.string("reseated").format(
            card=card.name,
            source_number=numeral(card.number),
            source_pattern=self._pattern(rws.pattern),
            deck_number=numeral(other.number),
            deck_pattern=self._pattern(deck.pattern),
        )

    def card_urls(self, deck: Deck) -> dict[str, str]:
        """The page of each of a deck's cards that has one."""
        if self.commentaries is None or self.rws is None:
            return {}
        keys = (c.key for c in deck.cards if c.key in CANONICAL_CARDS)
        seats = ((key, seat(key, deck.pattern, self.rws.pattern)) for key in keys)
        return {key: card_url(at) for key, at in seats if at is not None}

    def meanings(self, deck: Deck) -> list[Meaning]:
        """The text for each of a deck's cards, for its lightbox."""
        if self.commentaries is None or self.rws is None:
            return []
        source = self.commentaries.mcelroy
        written_for = {c.key: c for c in self.rws.cards}
        out = []
        for card in deck.cards:
            if card.key not in source.cards:  # a card beyond the 78
                continue
            written_at = seat(card.key, deck.pattern, source.pattern)
            if written_at is None:
                continue
            note = None
            if written_at != card.key:
                note = self._reseated(written_for[written_at], self.rws, card, deck)
            out.append(Meaning(card.key, card_url(written_at), source.cards[written_at], note))
        return out

    def other_names(self, key: str, rws: Deck) -> list[OtherName]:
        """What other decks call a card, with or without art. The most used names come first."""
        ours = _bare(next(c.name for c in rws.cards if c.key == key))
        found: dict[str, tuple[str, list[NamedBy]]] = {}
        for deck in sorted(self.export.decks, key=lambda d: d.name.casefold()):
            at = seat(key, rws.pattern, deck.pattern)
            card = next((c for c in deck.cards if c.key == at), None)
            if card is None:
                continue
            for shown in (card, *card.variants):
                name = _bare(shown.name)
                if name in ("", ours, _bare(_suit_name(card.key, deck))):
                    continue
                spelling, decks = found.get(name, (shown.name, []))
                if spelling[0].islower():  # The Magus, if any deck writes it so
                    spelling = shown.name
                if all(d.deck != deck.name for d in decks):
                    url = f"{self.deck_url(deck)}#{shown.key}"
                    decks.append(NamedBy(url, deck.name, shown is not card))
                found[name] = (spelling, decks)
        names = [OtherName(spelling, tuple(decks)) for spelling, decks in found.values()]
        return sorted(names, key=lambda n: (all(d.alt for d in n.decks), -len(n.decks)))

    def other_decks(self, key: str, rws: Deck) -> list[OtherDeck]:
        """The same card in every other deck with art."""
        out = []
        for deck in sorted(self.export.decks, key=lambda d: d.name.casefold()):
            art = self.joined.art.get(deck.uuid)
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
                note = self._reseated(
                    next(c for c in rws.cards if c.key == key), rws, card, deck
                )
            out.append(
                OtherDeck(
                    url=f"{self.deck_url(deck)}#{card.key}",
                    deck=deck.name,
                    tile=shown,
                    aspect=deck.aspect_ratio or DEFAULT_ASPECT,
                    credit=art.rights.attribution,
                    note=note,
                )
            )
        return out

    def card(self, key: str, rws: Deck, commentaries: Commentaries) -> dict[str, object]:
        names = {c.key: c.name for c in rws.cards}
        section = next(s for s in rws.sections if any(c.key == key for c in s.cards))
        art = self.joined.art.get(rws.uuid)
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
        shown = tile(next(c for c in rws.cards if c.key == key), art)

        return {
            "current": "meanings",
            "title": names[key],
            "page_title": self.copy.label("card-page-title").format(card=names[key]),
            "og_type": "article",
            "summary": ", ".join(text.keywords),
            "image": f"{SITE}{shown.large}" if shown.large is not None else None,
            "tile": shown,
            "size": art.large_size(key) if art and shown.large is not None else None,
            "placeholder": gradient(list(shown.bands), "180deg") if shown.bands else None,
            "aspect": rws.aspect_ratio or DEFAULT_ASPECT,
            "attribution": credit,
            "section": section,
            "section_url": f"{self.deck_url(rws)}#{section.key}",
            "text": text,
            "groups": mcelroy.groups_of(key),
            "waite": waite.cards[key],
            "waite_groups": waite.groups_of(key),
            "prev": link(CANONICAL_CARDS[at - 1]) if at else None,
            "next": link(CANONICAL_CARDS[at + 1]) if at + 1 < len(CANONICAL_CARDS) else None,
            "same_rank": same_rank,
            "names": self.other_names(key, rws),
            "others": self.other_decks(key, rws),
            "variant_suffix": VARIANT_SUFFIX,
        }

    def _major(self, card: Card, deck: Deck, url: str | None) -> Named:
        """A major's name in a deck, or a variant's, and the usual one if that's different."""
        if card.unnamed:
            return Named("", None, numeral(card.number), url, UNNAMED)
        key = card.key.split(":")[0]
        usual = {c.key: c.name for c in self.rws.cards} if self.rws is not None else {}
        at = None
        if self.rws is not None and key in CANONICAL_CARDS:
            at = seat(key, deck.pattern, self.rws.pattern)
        name, standard = card.name, usual.get(at or "")
        if standard is not None and at != key and name == usual[key]:
            name = ""  # the record has no name, and libarcana's is for another tradition
        if standard is not None and _bare(name) == _bare(standard):
            standard = None
        return Named(name, standard, numeral(card.number), url)

    def _same_tradition(self, deck: Deck) -> bool:
        """Whether an unusual name is a renamed card, and not just another tradition's."""
        return self.rws is not None and deck.pattern == self.rws.pattern

    def _renames(self, deck: Deck, on_page: bool) -> Markup | None:
        """The majors, suits and ranks a deck renames, linked if the page shows the cards."""
        if not self._same_tradition(deck):
            return None

        def link(key: str) -> str | None:
            return f"#{key}" if on_page else None

        majors = [
            self._major(c, deck, link(c.key))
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

    def _tile(self, card: Card, deck: Deck, art: Art | None) -> Tile:
        """A card on its deck's page. A renamed major has its usual name too."""
        shown = tile(card, art)
        # A suit's heading has its usual name
        if not self._same_tradition(deck) or not card.key.startswith("major_arcana."):
            return shown
        # An (alt) comes right after its card, which has the usual name already
        if shown.suffix:
            return shown
        return replace(shown, usual=self._major(card, deck, None).standard or "")

    def _roster(self, deck: Deck) -> Roster:
        urls = self.card_urls(deck)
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
                self._major(c, deck, urls.get(c.key))
                for s in deck.sections
                if s.key == "major_arcana"
                for c in s.cards
            ),
            tuple(
                (
                    key,
                    tuple(
                        Named(g.title or g.key.capitalize(), g.canonical_title) for g in groups
                    ),
                )
                for key, groups in minors
                if groups
            ),
            tuple(titled),
        )

    def _sources(self, deck: Deck, player: bool) -> list[Row]:
        """What the record was made from, and where to see the deck."""
        rows: list[tuple[str, str | Markup | None]] = [
            ("described-from", deck.described_from),
            ("packager", deck.packager if deck.described_from is not None else None),
            ("official-video", None if player else _titled_link(deck.official_video)),
            ("card-list", _titled_link(deck.card_list)),
        ]
        return [Row(self.copy.string(key), value) for key, value in rows if value is not None]

    def _video(self, deck: Deck) -> Video | None:
        """The official video, or else a guest's. A deck whose art is shown plays neither."""
        if deck.uuid in self.joined.art:
            return None
        if deck.official_video is not None:
            found = youtube_id(deck.official_video.url)
            return None if found is None else Video(found)
        guest = self.curated.guest_videos.get(deck.uuid)
        if guest is None:
            return None
        creator = _link(guest.channel, guest.creator)
        credit = self.copy.string("guest-video-credit").format(creator=creator)
        return Video(guest.youtube_id, credit)

    def deck(self, deck: Deck) -> dict[str, object]:
        art = self.joined.art.get(deck.uuid)
        with_cards = art is not None or deck.has_colors
        video = self._video(deck)
        sections = [
            (
                s,
                gradient(bands(s.cards)),
                [self._tile(c, deck, art) for c in with_variants(s.cards)],
            )
            for s in deck.sections
        ]
        backs = [tile(c, art) for c in deck.backs]
        tiles = [t for _, _, section in sections for t in section] + backs
        rated = [c for c in with_variants(deck.cards) if c.rating]
        rights = art.rights if art else deck.rights
        permalink = f"{SITE}/id/{deck.uuid}"
        image = next((t.large for t in tiles if t.large is not None), None)
        is_rws = deck.uuid == self.curated.card_pages
        summary = self.copy.label("rider-waite-smith-description") if is_rws else None

        return {
            "current": "meanings" if self.commentaries and is_rws else "index",
            "title": deck.name,
            "summary": summary,
            "image": None if image is None else f"{SITE}{image}",
            "deck": deck,
            "description": description(deck.description or ""),
            "aspect": deck.aspect_ratio or DEFAULT_ASPECT,
            "with_cards": with_cards,
            "roster": None if with_cards else self._roster(deck),
            "video": video,
            "row": gradient(bands(deck.cards)),
            "sections": sections,
            "backs": backs,
            "art": art,
            "download": art.download if art else None,
            "buy_host": None if deck.buy is None else host(deck.buy),
            "details": details(deck, with_cards, self._renames(deck, with_cards))
            + self._sources(deck, video is not None),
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
            "lightbox": any(t.small or t.bands for t in tiles),
            "lightbox_meta": rights.attribution,
            "meanings": self.meanings(deck),
            "card_urls": self.card_urls(deck),
        }
