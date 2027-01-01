import re
from pathlib import Path

import pytest

from cardstock.art import join
from cardstock.content import CONTENT, Content
from cardstock.curated import Curated
from cardstock.formats import long_date, numeral
from cardstock.inputs import read_export
from cardstock.look import Look
from cardstock.pages.video import youtube_id
from cardstock.render import Site
from cardstock.strings import STRINGS
from cardstock.urls import SITE
from tests.conftest import MANIFEST, SURROGATE, UUID, make_artwork, make_record


def build(
    export: Path,
    tmp_path: Path,
    art: Path | None,
    look: Path | None = None,
    copy: Path | None = None,
    curated: Curated | None = None,
) -> Path:
    e = read_export(export)
    out = tmp_path / "site"
    Site(e, join(list(e.decks), art), Content(copy), Look(look), curated or Curated()).write(
        out
    )
    return out


def test_pages_and_paths(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    for page in (
        "index.html",
        f"id/{UUID}/index.html",
        "about/index.html",
    ):
        assert (out / page).is_file(), page
    for asset in (
        "site.css",
        "favicon.svg",
        "dom.js",
        "site.js",
        "index.js",
        "lightbox.js",
        "wishlist.js",
    ):
        assert (out / "_" / "static" / asset).is_file(), asset


def test_the_header_links_the_about_page(export: Path, tmp_path: Path) -> None:
    html = (build(export, tmp_path, None) / "index.html").read_text()
    nav = html.split('<nav class="nav local">')[1].split("</nav>")[0]
    assert re.findall('href="([^"]+)"', nav) == ["/about/"]


def test_the_header_links_the_other_sites(export: Path, tmp_path: Path) -> None:
    html = (build(export, tmp_path, None) / "index.html").read_text()
    nav = html.split('<nav class="nav">')[1].split("</nav>")[0]
    assert re.findall('href="([^"]+)"', nav) == [
        "/",
        "https://arcana.land/blog/",
        "https://docs.arcana.land/",
    ]


def test_the_table_sorts_by_its_headings(export: Path, tmp_path: Path) -> None:
    html = (build(export, tmp_path, None) / "index.html").read_text()
    head, body = html.split('<table class="ixtable">')[1].split("</thead>")
    keys = re.findall(r'<button type="button" data-sort="(\w+)">', head)
    assert keys == ["title", "artist", "year", "tradition", "cards"]
    assert re.findall(r'aria-sort="(\w+)"><button type="button" data-sort="(\w+)"', head) == [
        ("ascending", "title")
    ]
    for key in keys:  # index.js reads the row's attribute of the same name
        assert f" data-{key}=" in body


def test_deck_page_with_art_has_images_and_a_lightbox(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, make_artwork(tmp_path / "ref"))
    html = (out / "id" / UUID / "index.html").read_text()
    assert '<dialog id="lb"' in html
    assert 'data-large="/_/art/open/h900/major_arcana/00.jpg"' in html
    assert 'src="/_/art/open/thumbnails/major_arcana/00.webp"' in html
    assert (out / "_/art/open/thumbnails/major_arcana/00.webp").is_file()
    assert not (out / "_/art/open/h100").exists()
    assert (out / "_/art/open/h900/major_arcana/00.jpg").is_file()
    assert "By A. Artist" in html  # the package's attribution, as the record has none


def test_deck_page_without_art_opens_its_palettes(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    html = (out / "id" / UUID / "index.html").read_text()
    assert '<dialog id="lb"' in html
    assert "<img" not in html
    assert "data-small" not in html
    fool = html.split('id="major_arcana.00">')[1].split("</figure>")[0]
    assert '<button class="field" type="button" data-card="major_arcana.00"' in fool
    assert 'data-hex="#f8e450"' in fool
    assert 'title="#' not in html
    assert "background:#f8e450" in html
    assert not (out / "_" / "art").exists()


def test_an_extra_card_has_its_own_row(export: Path, tmp_path: Path) -> None:
    page = Path("id", UUID, "index.html")
    assert "Extra card" not in (build(export, tmp_path, None) / page).read_text()
    manifest = MANIFEST + '[cards."major_arcana.hurt_heal"]\nname = "Hurt Heal"\nnumber = "∞"\n'
    record = make_record(export, manifest=manifest)
    (record / "surrogate/major_arcana/hurt_heal.toml").write_text(SURROGATE)
    html = (build(export, tmp_path, None) / page).read_text()
    assert '<dt>Extra card</dt><dd><a href="#major_arcana.hurt_heal">Hurt Heal</a></dd>' in html
    assert '<span class="num above">∞</span>' in html


def test_a_card_of_an_extra_rank_is_an_extra_card(export: Path, tmp_path: Path) -> None:
    record = make_record(export, manifest=MANIFEST + '[ranks.palace]\nname = "Palace"\n')
    for suit in ("wands", "cups"):
        folder = record / "surrogate/minor_arcana" / suit
        folder.mkdir(parents=True)
        (folder / "palace.toml").write_text(SURROGATE)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert (
        '<dt>Extra cards</dt><dd><a href="#minor_arcana.wands.palace">Palace of Wands</a>, '
        '<a href="#minor_arcana.cups.palace">Palace of Cups</a></dd>'
    ) in html
    assert 'id="minor_arcana.cups.palace"' in html


@pytest.mark.parametrize(
    ("count", "row"),
    [
        (1, '<dt>Extra card</dt><dd><a href="#major_arcana.22">Extra 22</a></dd>'),
        (5, '<a href="#major_arcana.26">Extra 26</a></dd>'),
        (6, '<a href="#major_arcana.27">Extra 27</a></dd>'),
    ],
)
def test_numbered_extras_are_all_named(
    export: Path, tmp_path: Path, count: int, row: str
) -> None:
    numbers = range(22, 22 + count)
    entries = "".join(f'[cards."major_arcana.{n}"]\nname = "Extra {n}"\n' for n in numbers)
    record = make_record(export, manifest=MANIFEST + entries)
    for n in numbers:
        (record / f"surrogate/major_arcana/{n}.toml").write_text(SURROGATE)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert row in html
    assert '<span class="num above">XXII</span>' in html


def test_the_artist_and_publisher_are_linked(export: Path, tmp_path: Path) -> None:
    page = Path("id", UUID, "index.html")
    html = (build(export, tmp_path, None) / page).read_text()
    assert "<dt>Artist</dt><dd>A. Artist</dd>" in html
    assert "<dt>Publisher</dt>" not in html
    manifest = MANIFEST.replace(
        "links = [",
        'publisher = "P & Co"\nlinks = [{ rel = "artist", url = "https://a.example" }, '
        '{ rel = "publisher", url = "https://p.example" }, ',
    )
    make_record(export, manifest=manifest)
    html = (build(export, tmp_path, None) / page).read_text()
    artist = '<a href="https://a.example" rel="noopener">A. Artist</a>'
    publisher = '<a href="https://p.example" rel="noopener">P &amp; Co</a>'
    assert f"<dt>Artist</dt><dd>{artist}</dd>" in html
    assert f"<dt>Publisher</dt><dd>{publisher}</dd>" in html


def test_the_description_and_website_are_shown(export: Path, tmp_path: Path) -> None:
    page = Path("id", UUID, "index.html")
    html = (build(export, tmp_path, None) / page).read_text()
    assert 'class="about"' not in html
    assert "<dt>Website</dt>" not in html
    manifest = MANIFEST.replace(
        "links = [",
        'description = "Cats & *dogs*.\\n\\nAnd birds."\n'
        'links = [{ rel = "homepage", url = "https://www.deck.example/tarot" }, ',
    )
    make_record(export, manifest=manifest)
    html = (build(export, tmp_path, None) / page).read_text()
    sidebar = html.split('<aside class="side">')[1]
    assert sidebar.lstrip().startswith(
        '<div class="about"><p>Cats &amp; <em>dogs</em>.</p>\n<p>And birds.</p></div>'
    )
    website = '<a href="https://www.deck.example/tarot" rel="noopener">deck.example</a>'
    assert f"<dt>Website</dt><dd>{website}</dd>" in html


def test_a_variant_follows_its_card(export: Path, tmp_path: Path) -> None:
    page = Path("id", UUID, "index.html")
    before = (build(export, tmp_path, None) / page).read_text()
    assert "<dt>Variant" not in before
    entry = '[cards."major_arcana.00:el_foolio"]\nname = "El Foolio"\n'
    record = make_record(export, manifest=MANIFEST + entry)
    (record / "surrogate/major_arcana/00.el_foolio.toml").write_text(
        SURROGATE.replace("#f8e450", "#ff0000")
    )
    ref = make_artwork(tmp_path / "ref")
    for h in (100, 900):
        folder = ref / f"open/h{h}/major_arcana"
        (folder / "00.el_foolio.jpg").write_bytes((folder / "00.jpg").read_bytes())
    out = build(export, tmp_path, ref)
    html = (out / page).read_text()
    ids = [part.split('"')[0] for part in html.split('<figure class="card" id="')[1:]]
    assert ids[:3] == ["major_arcana.00", "major_arcana.00:el_foolio", "major_arcana.01"]
    assert '<dt>Variant</dt><dd><a href="#major_arcana.00:el_foolio">El Foolio</a></dd>' in html
    assert "(alt)" not in html
    assert "<dt>Cards</dt><dd>79</dd>" in html
    index = (out / "index.html").read_text()
    assert 'data-cards="79"' in index
    assert '<td class="c-n odd">79</td>' in index
    assert 'data-large="/_/art/open/h900/major_arcana/00.el_foolio.jpg"' in html
    assert (out / "_/art/open/thumbnails/major_arcana/00.el_foolio.webp").is_file()
    # The deck's colors are its cards' colors: a variant doesn't count twice
    pool = '<div class="pool bleed" style="'
    assert html.split(pool)[1].split('"')[0] == before.split(pool)[1].split('"')[0]


def test_a_variant_with_its_cards_name_has_a_suffix(export: Path, tmp_path: Path) -> None:
    record = make_record(export)
    (record / "surrogate/major_arcana/00.other.toml").write_text(SURROGATE)
    ref = make_artwork(tmp_path / "ref")
    for h in (100, 900):
        folder = ref / f"open/h{h}/major_arcana"
        (folder / "00.other.jpg").write_bytes((folder / "00.jpg").read_bytes())
    html = (build(export, tmp_path, ref) / "id" / UUID / "index.html").read_text()
    label = 'The Fool <span class="alt">(alt)</span>'
    assert f'<a href="#major_arcana.00:other">{label}</a></dd>' in html
    assert f"<figcaption>{label}</figcaption>" in html
    assert 'data-suffix="(alt)" aria-label="View card: The Fool (alt)"' in html
    assert html.count('data-suffix="') == 1


def test_a_missing_page_renders_a_placeholder(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    assert "[missing about.md]" in (out / "about" / "index.html").read_text()


def test_the_shared_look_is_linked_and_copied(export: Path, tmp_path: Path, look: Path) -> None:
    out = build(export, tmp_path, None, look)
    html = (out / "index.html").read_text()
    links = [line for line in html.splitlines() if 'href="/_/look/' in line]
    assert [line.split('"')[3] for line in links] == [
        "/_/look/fonts.css",
        "/_/look/tokens.css",
        "/_/look/footer.css",
        "/_/look/swirl.css",
    ]
    assert '<footer class="net">shared footer</footer>' in html
    assert "fonts.googleapis.com" not in html
    assert (out / "_/look/fonts/forum/forum.woff2").is_file()
    assert not (out / "_/look/zensical.css").exists()


def test_the_swirl_heads_the_about_page_and_not_the_index(
    export: Path, tmp_path: Path, look: Path
) -> None:
    out = build(export, tmp_path, None, look)
    band = '<div class="band swirl">'
    assert "swirl.js" not in (out / "index.html").read_text()
    html = (out / "about/index.html").read_text()
    assert band in html
    assert 'src="/_/look/swirl.js"' in html
    assert 'class="pool bleed"' not in html
    # A deck's page keeps its own colors
    deck = (out / "id" / UUID / "index.html").read_text()
    assert band not in deck
    assert 'class="pool bleed"' in deck
    assert (out / "_/look/swirl.js").is_file()


def test_the_swirl_heads_a_deck_only_without_palettes(
    export: Path, tmp_path: Path, look: Path
) -> None:
    page = Path("id", UUID, "index.html")
    assert "swirl.js" not in (build(export, tmp_path, None, look) / page).read_text()
    make_bare(export, f'{{ rel = "x_official_video", url = "{VIDEO}" }}')
    assert "swirl.js" in (build(export, tmp_path, None, look) / page).read_text()


def test_without_the_look_there_is_no_swirl(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    assert "swirl" not in (out / "about/index.html").read_text()


def test_numerals() -> None:
    assert [numeral(n) for n in ("0", "9", "21", "24", "40", "99", "100", "∞", "")] == [
        "0",
        "IX",
        "XXI",
        "XXIV",
        "XL",
        "XCIX",
        "100",
        "∞",
        "",
    ]


def test_icons_are_inlined_and_their_licence_published(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    html = (out / "index.html").read_text()
    for name in ("sun", "moon", "menu"):
        assert f'class="lucide lucide-{name}"' in html, name
    assert (out / "_" / "static" / "icons" / "lucide" / "LICENSE").is_file()


def test_the_table_is_sorted_by_title(export: Path, tmp_path: Path) -> None:
    name = re.search(r'^name = "(.*)"$', MANIFEST, re.MULTILINE)
    assert name
    first = "22222222-2222-4222-8222-222222222222"
    last = "11111111-1111-4111-8111-111111111111"
    for uuid, title in ((last, "zebra"), (first, "Aardvark")):
        manifest = MANIFEST.replace(UUID, uuid).replace(name[0], f'name = "{title}"', 1)
        make_record(export, uuid, manifest)
    html = (build(export, tmp_path, None) / "index.html").read_text()
    places = [html.index(f"/id/{uuid}/") for uuid in (first, UUID, last)]
    assert places == sorted(places)


def test_the_deck_page_names_the_tradition(export: Path, tmp_path: Path) -> None:
    deck = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    row = re.search(
        r'popovertarget="([^"]+)"[^>]*>Tradition<.*?</dt><dd>Waite-Smith</dd>', deck
    )
    assert row is not None
    note = re.search(rf'<div class="note" id="{row[1]}" popover>.*?</div>', deck)
    assert note is not None
    marked = re.findall(r'<tr aria-current="true">.*?</tr>', note[0])
    assert len(marked) == 1
    assert "Waite-Smith</th><td>Strength</td><td>Justice</td>" in marked[0]
    assert note[0].count("<tr") == 4
    assert "<dt>Pattern</dt>" not in deck


@pytest.mark.parametrize(
    ("declared", "shown"),
    [
        ('pips = "scenic"\n', "Scenic"),
        ('pips = "emblematic"\n', "Emblematic"),
        ('pips = "unstated"\n', None),
        ("", None),
    ],
)
def test_the_details_say_what_kind_of_pips_a_deck_has(
    export: Path, tmp_path: Path, declared: str, shown: str | None
) -> None:
    make_record(export, manifest=MANIFEST.replace("[deck]\n", f"[deck]\n{declared}", 1))
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert re.findall(r"<dt>Pips</dt><dd>(.*?)</dd>", html) == (
        [] if shown is None else [shown]
    )


@pytest.mark.parametrize("tag", ["2026-12-27", "2026-12-27.2", "2026-12-27.10"])
def test_a_release_build_links_to_that_release(export: Path, tmp_path: Path, tag: str) -> None:
    (export / "SOURCE").write_text(f"{tag}\n")
    out = build(export, tmp_path, None, copy=CONTENT)
    html = (out / "about" / "index.html").read_text()
    url = f"https://github.com/arcanaland/tuckbox/releases/download/{tag}/tuckbox-{tag}.tar.gz"
    assert f'href="{url}" download' in html
    assert '<span class="n">' not in html  # no tarball here, so no size


@pytest.mark.parametrize(
    "source",
    ["840a213", "2026-12-27-dirty", "2026-12-27-3-gabc1234", "2026-12-27.1", "", None],
)
def test_any_other_build_has_no_database_download(
    export: Path, tmp_path: Path, source: str | None
) -> None:
    (export / "SOURCE").unlink()
    if source is not None:
        (export / "SOURCE").write_text(source)
    out = build(export, tmp_path, None, copy=CONTENT)
    html = (out / "about" / "index.html").read_text()
    assert "tuckbox/releases" not in html
    assert "unknown slot" not in html
    assert "database-download" not in html


def test_the_download_states_its_size_when_the_tarball_is_there(
    export: Path, tmp_path: Path
) -> None:
    (export / "SOURCE").write_text("2026-12-27\n")
    (export / "tuckbox-2026-12-27.tar.gz").write_bytes(b"\0" * 33436)
    html = (build(export, tmp_path, None, copy=CONTENT) / "about/index.html").read_text()
    assert '<span class="n">33.4 kB</span>' in html


@pytest.mark.parametrize(
    ("date", "shown"),
    [
        (None, None),
        ("2010", "2010"),
        ("1909-12", "December 1909"),
        ("2023-12-01", "December 1, 2023"),
    ],
)
def test_long_date(date: str | None, shown: str | None) -> None:
    assert long_date(date) == shown


def test_product_ids_have_readable_labels(export: Path, tmp_path: Path) -> None:
    ids = '[deck.product_ids]\nisbn = "978-1-4549-5831-4"\npublisher_sku = "10042973"\n\n'
    table = '[deck.content_rating."oars-1.1"]'
    make_record(export, manifest=MANIFEST.replace(table, ids + table))
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert "<dt>ISBN</dt><dd><code>978-1-4549-5831-4</code></dd>" in html
    assert "<dt>Publisher SKU</dt><dd><code>10042973</code></dd>" in html


def test_a_renamed_suit_is_followed_by_its_canonical_name(export: Path, tmp_path: Path) -> None:
    suits = '[suits]\nwands = { name = "Baton" }\ncups = { name = "Cups" }\n'
    record = make_record(export, manifest=MANIFEST + suits)
    for suit in ("wands", "cups"):
        (record / "surrogate/minor_arcana" / suit).mkdir(parents=True)
        (record / "surrogate/minor_arcana" / suit / "ace.toml").write_text(SURROGATE)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert '<h2>Baton <span class="canon">(Wands)</span></h2>' in html
    assert "<h2>Cups</h2>" in html
    assert "<h2>Major Arcana</h2>" in html


def test_a_deck_page_has_an_image_only_when_its_art_is_shown(
    export: Path, tmp_path: Path
) -> None:
    path = f"id/{UUID}/index.html"
    assert "og:image" not in (build(export, tmp_path, None) / path).read_text()
    out = build(export, tmp_path, make_artwork(tmp_path / "ref"))
    found = re.findall(r'<meta property="og:image" content="([^"]+)"', (out / path).read_text())
    assert len(found) == 1
    assert (out / found[0].removeprefix(f"{SITE}/")).is_file()


def test_a_page_with_no_text_for_it_has_no_description(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    assert "description" not in (out / "404.html").read_text().split("</head>")[0]
    assert '<meta name="description"' in (out / "about/index.html").read_text()


def test_there_is_a_page_for_missing_paths(export: Path, tmp_path: Path) -> None:
    html = (build(export, tmp_path, None) / "404.html").read_text()
    assert '<a class="logo" href="https://arcana.land/">' in html
    assert 'href="/_/static/site.css"' in html  # absolute: it's served at any path
    assert "canonical" not in html
    assert "og:" not in html


@pytest.mark.parametrize("with_art", [True, False])
@pytest.mark.parametrize("buy", [True, False])
def test_no_control_is_disabled(
    export: Path, tmp_path: Path, with_art: bool, buy: bool
) -> None:
    if not buy:
        links = 'links = [{ rel = "buy", url = "https://www.example.com/buy" }]\n'
        assert links in MANIFEST
        make_record(export, manifest=MANIFEST.replace(links, ""))
    out = build(export, tmp_path, make_artwork(tmp_path / "ref") if with_art else None)
    for page in out.rglob("*.html"):
        assert "disabled" not in page.read_text(), page
    html = (out / "id" / UUID / "index.html").read_text()
    assert ("Unavailable for purchase" in html) is not buy
    assert ('class="get primary" href="https://www.example.com/buy"' in html) is buy


def test_every_file_a_page_loads_is_an_asset_that_exists(
    export: Path, tmp_path: Path, look: Path
) -> None:
    out = build(export, tmp_path, make_artwork(tmp_path / "ref"), look)
    loaded = re.compile(r'(?:src|data-large|<link[^>]* href)="(/[^"]*)"')
    for page in out.rglob("*.html"):
        for url in loaded.findall(page.read_text()):
            assert url.startswith("/_/"), f"{page}: {url}"
            assert (out / url.lstrip("/")).is_file(), f"{page}: {url}"
    assert {p.name for p in out.iterdir() if p.is_dir()} == {
        "_",
        "about",
        "id",
        "wishlist",
    }


VIDEO = "https://www.youtube.com/watch?v=abcdefghi-1"


def video(rel: str, url: str, title: str) -> str:
    return f'{{ rel = "{rel}", url = "{url}", title = "{title}" }}'


OFFICIAL = video("x_official_video", VIDEO, "Official")
CREATOR_URL = "https://youtu.be/creator-vid"
CREATOR = video("x_card_list", CREATOR_URL, "Creator")


def outside_record(html: str) -> str:
    """A deck's page without its deck.toml, which links every URL."""
    before, _, rest = html.partition('<dialog id="record"')
    return before + rest.partition("</dialog>")[2]


def checked_against(source: str) -> str:
    return f'\n[app."land.arcana.decks"]\ncard_list_source = "{source}"\n'


def make_bare(export: Path, links: str, extra: str = "") -> Path:
    """A record without palettes. `links` are TOML tables, and `extra` ends the manifest."""
    manifest = MANIFEST.replace("links = [", f"links = [{links}, ").replace(
        "aspect_ratio = 0.57\n", 'packager = "A. Packager <a@example.com>"\n'
    )
    record = make_record(export, manifest=manifest + extra + checked_against("flip-through"))
    for palette in record.rglob("surrogate/**/*.toml"):
        palette.write_text("")
    return record


def test_a_deck_without_palettes_shows_its_video_and_no_cards(
    export: Path, tmp_path: Path
) -> None:
    make_bare(export, f'{{ rel = "x_official_video", url = "{VIDEO}", title = "Watch" }}')
    out = build(export, tmp_path, None)
    html = (out / "id" / UUID / "index.html").read_text()
    assert 'src="https://www.youtube-nocookie.com/embed/abcdefghi-1"' in html
    assert f'href="{VIDEO}"' not in outside_record(html)  # the player links to it
    assert 'class="card"' not in html
    assert 'class="pool' not in html
    assert 'href="#major_arcana' not in html  # the rated card isn't on the page
    assert "<dt>Cards</dt><dd>78</dd>" in html
    assert "Aspect ratio" not in html  # the record gives none
    assert "<dt>Rights</dt>" in html
    assert "<dt>Palettes</dt>" not in html
    assert "<dd>Flip Through <" in html
    assert "A. Packager" not in outside_record(html)
    note = re.search(
        r'<dt><button class="term"[^>]* popovertarget="([^"]+)"[^>]*>Source<', html
    )
    assert note is not None
    assert f'id="{note[1]}" popover>A video or physical deck' in html
    assert "i.ytimg.com" not in html
    index = (out / "index.html").read_text()
    assert 'class="cov"' not in index
    assert "<iframe" not in index


def test_an_extra_card_is_named_but_not_linked_without_cards(
    export: Path, tmp_path: Path
) -> None:
    record = make_bare(
        export,
        f'{{ rel = "x_official_video", url = "{VIDEO}" }}',
        '[cards."major_arcana.22"]\nname = "Extra"\n',
    )
    (record / "surrogate/major_arcana/22.toml").write_text("")
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert "<dt>Extra card</dt><dd>Extra</dd>" in html


@pytest.mark.parametrize(
    "link",
    [
        '{ rel = "x_card_list", url = "https://example.com/gallery", title = "Watch" }',
        '{ rel = "x_official_video", url = "https://example.com/v", title = "Watch" }',
    ],
)
def test_a_link_that_isnt_to_youtube_is_only_a_link(
    export: Path, tmp_path: Path, link: str
) -> None:
    make_bare(export, link)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert "<iframe" not in html
    assert 'rel="noopener">Watch</a>' in html


@pytest.mark.parametrize(
    ("rel", "url"), [("x_official_video", VIDEO), ("x_card_list", CREATOR_URL)]
)
@pytest.mark.parametrize("with_art", [True, False])
def test_a_deck_with_palettes_has_a_player_unless_its_art_is_shown(
    export: Path, tmp_path: Path, with_art: bool, rel: str, url: str
) -> None:
    manifest = MANIFEST.replace("links = [", f"links = [{video(rel, url, 'Watch')}, ")
    make_record(export, manifest=manifest)
    art = make_artwork(tmp_path / "ref") if with_art else None
    html = (build(export, tmp_path, art) / "id" / UUID / "index.html").read_text()
    assert (f'href="{url}"' in outside_record(html)) is with_art
    assert html.count("<iframe") == (0 if with_art else 1)
    assert 'id="major_arcana.00"' in html


OFFICIAL_MARK = '<span class="official">'


def source_row(html: str) -> str | None:
    """What the Source row says, or None without the row."""
    found = re.search(r">Source</button>.*?</dt><dd>(.*?)</dd>", html)
    return None if found is None else str(found[1])


@pytest.mark.parametrize(
    ("links", "marked"),
    [
        (OFFICIAL, True),
        (CREATOR, False),
        (f"{OFFICIAL}, {CREATOR}", False),  # the creator's shows the whole deck
    ],
)
def test_only_an_official_flip_through_has_a_check_mark(
    export: Path, tmp_path: Path, links: str, marked: bool
) -> None:
    make_bare(export, links)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    row = source_row(html)
    assert row is not None
    assert row.startswith("Flip Through")
    assert (OFFICIAL_MARK in row) is marked
    assert html.count(OFFICIAL_MARK) == marked
    assert ('<div class="legend">' in html) is marked  # the note explains it


def test_a_personal_copy_has_no_check_mark(export: Path, tmp_path: Path) -> None:
    manifest = MANIFEST.replace("links = [", f"links = [{OFFICIAL}, ")
    make_record(export, manifest=manifest + checked_against("packager-owned-copy"))
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert source_row(html) == "Personal copy"


@pytest.mark.parametrize(
    "app",
    [
        "",  # as in tuckbox's older releases
        '\n[app."land.arcana.decks"]\nswatch_source = "packager-owned-copy"\n',
        checked_against("open-package"),
        checked_against("a-later-value"),
    ],
)
def test_no_other_source_has_a_row(export: Path, tmp_path: Path, app: str) -> None:
    make_record(export, manifest=MANIFEST + app)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert source_row(html) is None


def test_a_creators_video_plays_with_a_credit(export: Path, tmp_path: Path) -> None:
    make_bare(export, CREATOR)
    out = build(export, tmp_path, None)
    html = (out / "id" / UUID / "index.html").read_text()
    assert html.count("<iframe") == 1
    assert 'src="https://www.youtube-nocookie.com/embed/creator-vid"' in html
    assert str(Content().string("creator-video-credit")) in html
    assert CREATOR_URL not in outside_record(html)  # the player links to it
    assert "<iframe" not in (out / "index.html").read_text()


def test_an_official_video_plays_before_a_creators(export: Path, tmp_path: Path) -> None:
    make_bare(export, f"{CREATOR}, {OFFICIAL}")
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert html.count("<iframe") == 1
    assert 'src="https://www.youtube-nocookie.com/embed/abcdefghi-1"' in html
    assert str(Content().string("creator-video-credit")) not in html
    assert VIDEO not in outside_record(html)
    assert f'href="{CREATOR_URL}" rel="noopener">Creator</a>' in outside_record(html)


def test_a_creators_video_plays_when_the_official_one_cant(
    export: Path, tmp_path: Path
) -> None:
    elsewhere = video("x_official_video", "https://example.com/v", "Official")
    make_bare(export, f"{elsewhere}, {CREATOR}")
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert 'src="https://www.youtube-nocookie.com/embed/creator-vid"' in html
    assert 'href="https://example.com/v" rel="noopener">Official</a>' in outside_record(html)


@pytest.mark.parametrize(
    ("url", "found"),
    [
        (VIDEO, "abcdefghi-1"),
        ("https://youtube.com/watch?t=5&v=abcdefghi-1", "abcdefghi-1"),
        ("https://youtu.be/abcdefghi-1?si=x", "abcdefghi-1"),
        ("https://www.youtube.com/watch?v=abc", None),
        ("https://www.youtube.com/@channel", None),
        ("https://youtube.com.example.com/watch?v=abcdefghi-1", None),
        ('https://youtu.be/abcdefghi"1', None),
        ("javascript://youtu.be/abcdefghi-1", None),
    ],
)
def test_youtube_id(url: str, found: str | None) -> None:
    assert youtube_id(url) == found


PATTERNS = {
    "deck-page-title-flip-through": "All of {deck}",
    "deck-page-title": "About {deck}",
    "deck-description-video": "Watch {deck}",
    "deck-description": "{deck}[ by {artist}][, from {publisher}][ ({year})]: {cards} cards",
}


def build_with_patterns(export: Path, tmp_path: Path, art: Path | None = None) -> Path:
    e, out = read_export(export), tmp_path / "site"
    copy = Content(None, STRINGS | PATTERNS)
    Site(e, join(list(e.decks), art), copy, Look(None), Curated()).write(out)
    return out


@pytest.mark.parametrize(
    ("links", "source", "title"),
    [
        (CREATOR, "packager-owned-copy", "All of"),
        (OFFICIAL, "flip-through", "All of"),
        (OFFICIAL, "packager-owned-copy", "About"),
        (f"{OFFICIAL}, {CREATOR}", "flip-through", "About"),  # the creator's isn't playing
        (video("x_card_list", "https://example.com/v", "V"), "flip-through", "About"),
    ],
)
def test_only_a_video_of_every_card_is_a_flip_through_in_the_title(
    export: Path, tmp_path: Path, links: str, source: str, title: str
) -> None:
    manifest = MANIFEST.replace("links = [", f"links = [{links}, ")
    make_record(export, manifest=manifest + checked_against(source))
    html = (build_with_patterns(export, tmp_path) / "id" / UUID / "index.html").read_text()
    assert f"<title>{title} Test Deck | Arcana Land</title>" in html
    assert '<meta property="og:title" content="Test Deck">' in html


def test_a_deck_with_a_video_has_its_own_description(export: Path, tmp_path: Path) -> None:
    make_record(export, manifest=MANIFEST.replace("links = [", f"links = [{OFFICIAL}, "))
    html = (build_with_patterns(export, tmp_path) / "id" / UUID / "index.html").read_text()
    assert '<meta name="description" content="Watch Test Deck">' in html


def test_a_name_that_ends_with_a_period_gets_no_second_one(
    export: Path, tmp_path: Path
) -> None:
    manifest = MANIFEST.replace(
        'artist = "A. Artist"', 'artist = "A. Artist"\npublisher = "P, Inc."'
    )
    make_record(export, manifest=manifest)
    html = (build(export, tmp_path, None) / "id" / UUID / "index.html").read_text()
    assert "by A. Artist, published by P, Inc. Metadata" in html


def test_a_deck_whose_art_is_shown_has_the_plain_title(export: Path, tmp_path: Path) -> None:
    manifest = MANIFEST.replace("links = [", f"links = [{CREATOR}, ")
    make_record(export, manifest=manifest)
    out = build_with_patterns(export, tmp_path, make_artwork(tmp_path / "ref"))
    html = (out / "id" / UUID / "index.html").read_text()
    assert "<title>About Test Deck | Arcana Land</title>" in html


@pytest.mark.parametrize(
    ("change", "shown"),
    [
        (("", ""), "Test Deck by A. Artist (1909): 78 cards"),
        (('artist = "A. Artist"\n', ""), "Test Deck (1909): 78 cards"),
        (('published_date = "1909-12"\n', ""), "Test Deck by A. Artist: 78 cards"),
        (
            ('artist = "A. Artist"', 'artist = "A. Artist"\npublisher = "P & Co"'),
            "Test Deck by A. Artist, from P &amp; Co (1909): 78 cards",
        ),
        (
            ('artist = "A. Artist"', 'artist = "A. Artist"\npublisher = "A. Artist"'),
            "Test Deck by A. Artist (1909): 78 cards",
        ),
    ],
)
def test_a_decks_description_leaves_out_what_its_record_doesnt_have(
    export: Path, tmp_path: Path, change: tuple[str, str], shown: str
) -> None:
    make_record(export, manifest=MANIFEST.replace(*change, 1))
    html = (build_with_patterns(export, tmp_path) / "id" / UUID / "index.html").read_text()
    for tag in ('name="description"', 'property="og:description"'):
        assert f'<meta {tag} content="{shown}">' in html


def test_the_index_plays_the_chosen_videos_over_every_deck(
    export: Path, tmp_path: Path
) -> None:
    first, second, without = (f"{n}1111111-1111-4111-8111-111111111111" for n in (3, 1, 2))
    manifest = MANIFEST.replace("links = [", f"links = [{CREATOR}, ")
    for uuid in (first, second):
        make_record(export, uuid, manifest.replace(UUID, uuid))
    make_record(export, without)
    curated = Curated(videos=(without, first, second))
    html = (build(export, tmp_path, None, curated=curated) / "index.html").read_text()
    top, table = html.split('<table class="ixtable">')
    assert top.count("<iframe") == 2  # a deck with no video has no player
    assert 'embed/creator-vid"' in top
    assert str(Content().string("creator-video-credit")) in top
    links = re.findall(r'<a class="t" href="/id/([^/]+)/">', top)
    assert links == [first, second]  # in the order chosen
    assert "autoplay" not in html
    assert "i.ytimg.com" not in html
    rows = re.findall(r'<a class="t" href="/id/([^/]+)/">', table)
    assert sorted(rows) == sorted([UUID, first, second, without])
