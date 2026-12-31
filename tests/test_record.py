"""A deck's deck.toml: the file, and the page that shows it."""

import html
import re
from pathlib import Path

import pytest

from cardstock.record import highlight
from tests.conftest import MANIFEST, SURROGATE, UUID, make_names, make_record
from tests.test_render import build

COMMENTED = MANIFEST.replace('artist = "A. Artist"', 'artist = "Æ. <Artist>"  # no AI here')


def shown(page: Path) -> str:
    """The HTML of the file in a deck's page."""
    found = re.search(r"<pre[^>]*><code>(.*?)</code></pre>", page.read_text(), re.DOTALL)
    assert found is not None
    return str(found.group(1))


def test_the_file_is_published_as_written(export: Path, tmp_path: Path) -> None:
    record = make_record(export, manifest=COMMENTED)
    make_names(export)
    out = build(export, tmp_path, None)
    published = out / "test-deck" / "deck.toml"
    assert published.read_bytes() == (record / "deck.toml").read_bytes()
    assert (
        "/test-deck/deck.toml\n  Content-Type: text/plain; charset=utf-8\n"
        in (out / "_headers").read_text()
    )
    assert (
        'href="/test-deck/deck.toml" data-record'
        in (published.parent / "index.html").read_text()
    )


def test_the_page_shows_the_whole_file(export: Path, tmp_path: Path) -> None:
    make_record(export, manifest=COMMENTED)
    out = build(export, tmp_path, None)
    code = shown(out / "id" / UUID / "index.html")
    assert html.unescape(re.sub(r"<[^>]+>", "", code)) == COMMENTED
    assert '<span class="c"># no AI here</span>' in code


def test_links_lead_to_urls_and_to_the_cards_on_the_page(export: Path, tmp_path: Path) -> None:
    record = make_record(export)
    page = tmp_path / "site" / "id" / UUID / "index.html"
    url = '<a href="https://www.example.com/buy" rel="noopener">https://www.example.com/buy</a>'
    card = '<a href="#major_arcana.06">major_arcana.06</a>'

    (record / "surrogate" / "major_arcana" / "06.toml").write_text(SURROGATE)
    build(export, tmp_path, None)
    assert url in shown(page)
    assert card in shown(page)
    assert 'id="major_arcana.06"' in page.read_text()

    for palette in record.glob("surrogate/major_arcana/*.toml"):
        palette.unlink()
    build(export, tmp_path, None)
    assert url in shown(page)
    assert card not in shown(page)


@pytest.mark.parametrize("value", ["javascript:alert(1)", "land.arcana/pattern/thoth"])
def test_nothing_else_is_a_link(value: str) -> None:
    assert "<a" not in highlight(f'x = "{value}"\n')


def test_only_a_release_build_links_to_github(export: Path, tmp_path: Path) -> None:
    page = tmp_path / "site" / "id" / UUID / "index.html"
    build(export, tmp_path, None)
    assert "/tuckbox/blob/" not in page.read_text()
    (export / "SOURCE").write_text("2026-12-31\n")
    build(export, tmp_path, None)
    url = f"https://github.com/arcanaland/tuckbox/blob/2026-12-31/records/00/{UUID}/deck.toml"
    assert f'href="{url}"' in page.read_text()
