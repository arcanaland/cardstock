"""Render into a static site."""

import shutil
from importlib.resources import files
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape
from markupsafe import Markup, escape

from cardstock import thumbnails
from cardstock.arcana import CANONICAL_CARDS, SUITS
from cardstock.art import ASSETS, IMAGE_SUFFIXES, Join
from cardstock.channels import Channels
from cardstock.commentary import REVERSED, Commentaries
from cardstock.content import Content
from cardstock.curated import Curated
from cardstock.inputs import Export
from cardstock.look import Look
from cardstock.materials import CardPages, Materials
from cardstock.pages import card, deck, index, wishlist
from cardstock.record import FILE
from cardstock.urls import canonical_url, card_url, release_url

NOT_FOUND = "404.html"
WISHLIST = "wishlist/index.html"
TOML_TYPE = "text/plain; charset=utf-8"

# Icons from Lucide (lucide.dev).
ICONS = files("cardstock") / "static" / "icons" / "lucide"

PROSE = (("about", "/about/", "About"),)


def icon(name: str, size: int) -> Markup:
    """A Lucide icon as inline SVG."""
    svg = (ICONS / f"{name}.svg").read_text().strip()
    return Markup(
        svg.replace("<svg ", f'<svg width="{size}" height="{size}" aria-hidden="true" ', 1)
    )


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
        channels: Channels | None = None,
    ) -> None:
        rws = next((d for d in export.decks if d.uuid == curated.card_pages), None)
        card_pages = None
        if commentaries is not None:
            if rws is None:
                raise SiteError(f"no deck {curated.card_pages}, which the card pages show")
            if gone := set(CANONICAL_CARDS) - {c.key for c in rws.cards}:
                raise SiteError(f"{rws.name} has no {', '.join(sorted(gone))}")
            card_pages = CardPages(rws, commentaries)
        self.materials = Materials(
            export, joined, copy, curated, rws, card_pages, channels or {}
        )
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
            "nav": self._nav(),
            "local_nav": PROSE,
            "footer": look.footer,
            "look_css": look.css,
            "swirl": look.swirl,
            "copy": copy,
            "icon": icon,
            "label": self.label,
        }

    def _nav(self) -> list[tuple[str, str, str]]:
        """The links in the header of every arcana.land site."""
        meanings = []
        if self.materials.card_pages is not None:
            label = self.copy.label("nav-meanings")
            meanings = [
                ("meanings", self.materials.deck_url(self.materials.card_pages.deck), label)
            ]
        return [
            ("index", "/", "Decks"),
            *meanings,
            ("news", "https://arcana.land/blog/", "News"),
            ("docs", "https://docs.arcana.land/", "Docs"),
        ]

    def label(self, key: str) -> str:
        """An entry's label. A reversed one without its own is made from its upright's."""
        if key.startswith(REVERSED) and not self.copy.has(key):
            upright = self.copy.label(key.removeprefix(REVERSED))
            return self.copy.label("reversed_label").format(label=upright)
        return self.copy.label(key)

    def write(self, out: Path, cache: Path | None = None) -> list[Path]:
        """Write the site. Thumbnails are kept in `cache`, if given, for the next build."""
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        self.unwritten = {}
        materials = self.materials
        pages = [
            self._page(out, "index.html", "index.html", **index.context(materials)),
            self._page(
                out,
                NOT_FOUND,
                "404.html",
                current=None,
                title=self.copy.label("not-found-heading"),
            ),
            self._page(out, WISHLIST, "wishlist.html", **wishlist.context(materials)),
        ]

        for d in materials.export.decks:
            pages.append(
                self._page(
                    out,
                    f"{materials.deck_url(d)}index.html",
                    "deck.html",
                    **deck.context(materials, d),
                )
            )
            record = out / materials.deck_url(d).lstrip("/") / FILE
            record.write_bytes(d.toml.encode())

        if materials.card_pages is not None:
            for key in CANONICAL_CARDS:
                context = card.context(materials, materials.card_pages, key)
                pages.append(
                    self._page(out, f"{card_url(key)}index.html", "card.html", **context)
                )

        slots = {"database-download": self.database_download()}

        for name, _, label in PROSE:
            prose = self.copy.page(name, slots)
            pages.append(
                self._page(
                    out,
                    f"{name}/index.html",
                    "prose.html",
                    current=name,
                    title=prose.title or label,
                    html=prose.html,
                    summary=self.copy.label(f"{name}-description"),
                )
            )

        assets = out / ASSETS.lstrip("/")
        shutil.copytree(Path(str(files("cardstock") / "static")), assets / "static")
        self.look.copy_into(assets)

        for art in materials.joined.art.values():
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
                for art in materials.joined.art.values()
                for url, source in art.thumbnails.items()
            },
            cache,
        )
        self._write_headers(out)
        self._write_redirects(out)
        self._write_sitemap(out, pages)

        return pages

    def _write_sitemap(self, out: Path, pages: list[Path]) -> None:
        """The canonical URL of every page but the 404 and the wishlist."""
        paths = [p.relative_to(out).as_posix() for p in pages]
        urls = [canonical_url(path) for path in paths if path not in (NOT_FOUND, WISHLIST)]
        (out / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{escape(url)}</loc></url>\n" for url in urls)
            + "</urlset>\n"
        )

    def _write_headers(self, out: Path) -> None:
        """The host's headers file. Browsers show a text file, but download a TOML one."""
        (out / "_headers").write_text(
            "".join(
                f"{self.materials.deck_url(d)}{FILE}\n  Content-Type: {TOML_TYPE}\n"
                for d in self.materials.export.decks
            )
        )

    def _write_redirects(self, out: Path) -> None:
        """The host's redirects file, once no deck can take a directory the site uses."""
        names = self.materials.export.names
        if names is None:
            return

        ours = {p.name for p in out.iterdir() if p.is_dir()} - set(names.decks.values())
        ours.discard(ASSETS.lstrip("/"))
        if loose := sorted(ours - names.reserved):
            raise SiteError(f"names.json doesn't reserve {', '.join(loose)}")

        lines = [
            f"{path}{file} {page}{file.lstrip('/')} 301\n"
            for path, page in names.redirects().items()
            for file in ("", f"/{FILE}")
        ]
        if self.materials.card_pages is not None:
            # A card's path, cut short. Not permanent, as these could be pages one day
            page = self.materials.deck_url(self.materials.card_pages.deck)
            short = ("/major", "/minor", *(f"/minor/{suit}" for suit in SUITS))
            lines += [f"{path} {page} 302\n" for path in short]
        lines.append("/submit /about/ 301\n")  # it was a page once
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
        export = self.materials.export
        release = export.release
        if release is None:
            return Markup("")
        template = self.env.get_template("database-download.html")
        return Markup(
            template.render(
                **self.common,
                release_url=release_url(release),
                size=export.archive_bytes,
            )
        )
