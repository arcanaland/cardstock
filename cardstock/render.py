"""Render into a static site."""

import re
import shutil
from calendar import month_name
from collections.abc import Iterable
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape
from markupsafe import Markup

from cardstock import thumbnails
from cardstock.arcana import Card, Deck, Rights
from cardstock.art import ASSETS, IMAGE_SUFFIXES, Art, Join
from cardstock.color import Band, compress, gradient, pooled
from cardstock.content import Content, description
from cardstock.inputs import Export

SITE = "https://decks.arcana.land"
RELEASES = "https://github.com/arcanaland/tuckbox/releases/download"

# The shared look
LOOK_CSS = ("fonts.css", "tokens.css", "footer.css", "swirl.css")
SWIRL_JS = "swirl.js"
DEFAULT_ASPECT = 0.58

# Icons from Lucide (lucide.dev).
ICONS = files("cardstock") / "static" / "icons" / "lucide"

NAV = (("index", "/", "Decks"), ("about", "/about/", "About"), ("submit", "/submit/", "Submit"))
TRADITIONS = {
    "rider-waite-smith": "Waite-Smith",
    "thoth": "Thoth",
    "tarot-de-marseille": "Marseille",
}
NO_TRADITION = "Not recorded"
PRODUCT_IDS = {"isbn": "ISBN", "publisher_sku": "Publisher SKU"}
ROMAN_TENS = ("", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC")
ROMAN_ONES = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")

# Follows the name of a variant that has the same name as its card
VARIANT_SUFFIX = "(alt)"

# The index's fanned cards: the Fool left, the World right, the Magician in front (last, on top)
FAN = (("l", "major_arcana.00"), ("r", "major_arcana.21"), ("m", "major_arcana.01"))

# The decks at the top of the index
FEATURED = (
    "8c5dff9f-aa7b-4e6f-9eb8-0d59abce32e9",  # Rider-Waite-Smith Tarot
    "2025e2c1-7b25-4d39-875f-de592825eb47",  # CBD Tarot de Marseille
    "a66a83f2-cf27-4308-ba57-8c13890e4885",  # Aquatic Tarot
)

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


@dataclass(frozen=True)
class Row:
    label: str
    value: str | Markup


@dataclass(frozen=True)
class Item:
    """One deck on the index."""

    deck: Deck
    url: str
    year: str | None
    tradition: str
    gradient: str
    art: Art | None
    fan: tuple[tuple[str, Tile], ...]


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
        suffix=VARIANT_SUFFIX if card.alt else "",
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


def card_label(card: Card) -> Markup:
    """The card's name, or its number when it has none, and "(alt)" if its card shares it."""
    name = Markup("{}").format(card.name or card.number)
    if not card.alt:
        return name
    return name + Markup(' <span class="alt">{}</span>').format(VARIANT_SUFFIX)


def _card_links(cards: list[Card]) -> Markup:
    link = Markup('<a href="#{}">{}</a>')
    return Markup(", ").join(link.format(c.key, card_label(c)) for c in cards)


def details(deck: Deck) -> list[Row]:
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
        ("Extra cards" if len(extras) > 1 else "Extra card", _card_links(extras)),
        ("Variants" if len(variants) > 1 else "Variant", _card_links(variants)),
        ("Tradition", None if deck.pattern is None else tradition(deck.pattern)),
        ("Language", Markup(", ").join(code.format(tag) for tag in deck.artwork_language)),
    ]
    return [Row(k, v) for k, v in rows if v is not None and v != ""]


def attribution(rights: Rights, with_art: bool) -> list[Row]:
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
        if rights.license is not None:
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
    def __init__(self, export: Export, joined: Join, copy: Content, look: Look) -> None:
        self.export = export
        self.joined = joined
        self.copy = copy
        self.look = look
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
            "nav": NAV,
            "footer": look.footer,
            "look_css": look.css,
            "swirl": look.swirl,
            "copy": copy,
            "icon": icon,
        }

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
                "404.html",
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

        slots = {"database-download": self.database_download()}

        for name in ("about", "submit"):
            prose = self.copy.page(name, slots)
            label = next(label for key, _, label in NAV if key == name)
            pages.append(
                self._page(
                    out,
                    f"{name}/index.html",
                    "prose.html",
                    current=name,
                    title=prose.title or label,
                    html=prose.html,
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

        return pages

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
        (out / "_redirects").write_text("".join(lines))

    def _page(self, out: Path, path: str, template: str, **context: object) -> Path:
        target = out / path.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.env.get_template(template).render(**self.common, **context))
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
            gradient(row),
            art,
            fan,
        )

    def index(self) -> dict[str, object]:
        items = [self.item(d) for d in self.export.decks]
        by_uuid = {it.deck.uuid: it for it in items}
        gallery = [by_uuid[uuid] for uuid in FEATURED if uuid in by_uuid]

        rest = sorted(
            (it for it in items if it.deck.uuid not in FEATURED),
            key=lambda it: it.deck.name.casefold(),
        )

        groups = (
            ("index-group-art", [it for it in rest if it.art]),
            ("index-group-palette", [it for it in rest if not it.art]),
        )

        return {
            "current": "index",
            "title": None,
            "gallery": gallery,
            "rest": rest,
            "groups": [(key, group) for key, group in groups if group],
        }

    def deck(self, deck: Deck) -> dict[str, object]:
        art = self.joined.art.get(deck.uuid)
        sections = [
            (s, gradient(bands(s.cards)), [tile(c, art) for c in with_variants(s.cards)])
            for s in deck.sections
        ]
        backs = [tile(c, art) for c in deck.backs]
        rated = [c for c in with_variants(deck.cards) if c.rating]
        rights = art.rights if art else deck.rights
        permalink = f"{SITE}/id/{deck.uuid}"

        return {
            "current": "index",
            "title": deck.name,
            "deck": deck,
            "description": description(deck.description or ""),
            "aspect": deck.aspect_ratio or DEFAULT_ASPECT,
            "row": gradient(bands(deck.cards)),
            "sections": sections,
            "backs": backs,
            "art": art,
            "download": art.download if art else None,
            "buy_host": None if deck.buy is None else host(deck.buy),
            "details": details(deck),
            "rating": [Row(oars_label(k), v) for k, v in deck.rating],
            "rated": [
                (
                    c.key,
                    card_label(c),
                    ", ".join(f"{oars_label(k).lower()} {v}" for k, v in c.rating),
                )
                for c in rated
            ],
            "attribution": attribution(rights, art is not None),
            "permalink": permalink,
            "permalink_path": f"/id/{deck.uuid}/",
            "permalink_short": f"/id/{deck.uuid[:8]}…",
            "product_ids": [Row(PRODUCT_IDS.get(k, k.upper()), v) for k, v in deck.product_ids],
            "lightbox_meta": art.rights.attribution if art else None,
        }
