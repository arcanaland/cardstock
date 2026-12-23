from pathlib import Path

from cardstock.art import join
from cardstock.content import Content
from cardstock.inputs import read_export
from cardstock.render import Look, Site, numeral
from tests.conftest import UUID, make_artwork


def build(export: Path, tmp_path: Path, art: Path | None, look: Path | None = None) -> Path:
    e = read_export(export, tmp_path / "cache")
    out = tmp_path / "site"
    Site(e, join(list(e.decks), art), Content(None, {}), Look(look)).write(out)
    return out


def test_pages_and_paths(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    for page in (
        "index.html",
        f"id/{UUID}/index.html",
        "about/index.html",
        "submit/index.html",
    ):
        assert (out / page).is_file(), page
    for asset in ("site.css", "site.js", "index.js", "lightbox.js"):
        assert (out / "static" / asset).is_file(), asset


def test_deck_page_with_art_has_images_and_a_lightbox(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, make_artwork(tmp_path / "ref"))
    html = (out / "id" / UUID / "index.html").read_text()
    assert '<dialog id="lb"' in html
    assert 'data-large="/art/open/h900/major_arcana/00.jpg"' in html
    assert (out / "art/open/h100/major_arcana/00.jpg").is_file()
    assert (out / "art/open/h900/major_arcana/00.jpg").is_file()
    assert "By A. Artist" in html  # the package's attribution, not the record's


def test_deck_page_without_art_has_palettes_only(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    html = (out / "id" / UUID / "index.html").read_text()
    assert "<dialog" not in html
    assert "<img" not in html
    assert "background:#f8e450" in html
    assert not (out / "art").exists()


def test_missing_copy_renders_todo_markers(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    assert "TODO(human)" in (out / "about" / "index.html").read_text()
    assert "TODO(human): buy-button" in (out / "id" / UUID / "index.html").read_text()


def test_the_shared_look_is_linked_and_copied(export: Path, tmp_path: Path, look: Path) -> None:
    out = build(export, tmp_path, None, look)
    html = (out / "index.html").read_text()
    links = [line for line in html.splitlines() if 'href="/look/' in line]
    assert [line.split('"')[3] for line in links] == [
        "/look/fonts.css",
        "/look/tokens.css",
        "/look/footer.css",
    ]
    assert '<footer class="net">shared footer</footer>' in html
    assert "fonts.googleapis.com" not in html
    assert (out / "look/fonts/forum/forum.woff2").is_file()
    assert not (out / "look/zensical.css").exists()
    assert not (out / "look/swirl.js").exists()


def test_numerals() -> None:
    assert [numeral(n) for n in ("0", "21", "22", "∞", "")] == ["0", "XXI", "22", "∞", ""]
