"""The wishlist page, and the button on a deck's page. What they do is in wishlist.js."""

import re
from pathlib import Path

import pytest

from cardstock.curated import Curated
from cardstock.render import SiteError
from tests.conftest import MANIFEST, UUID, make_names, make_record
from tests.test_render import build

OTHER = "11111111-1111-4111-8111-111111111111"
MERGED = "22222222-2222-4222-8222-222222222222"


def rows(site: Path) -> list[str]:
    html = (site / "wishlist" / "index.html").read_text()
    return [m.group() for m in re.finditer(r'<tr class="ixi".*?</tr>', html, re.DOTALL)]


def test_every_deck_has_a_hidden_row(export: Path, tmp_path: Path) -> None:
    make_record(export, OTHER, MANIFEST.replace(UUID, OTHER).replace("Test Deck", "Another"))
    names = {"test-deck": UUID, "another": OTHER}
    make_names(export, decks={uuid: name for name, uuid in names.items()}, names=names)
    # A featured deck isn't in the index's table, but can be wanted
    found = rows(build(export, tmp_path, None, curated=Curated(featured=(UUID,))))
    assert [re.findall(r'data-title="([^"]*)"', row) for row in found] == [
        ["Another"],
        ["Test Deck"],
    ]
    for row in found:
        assert row.startswith('<tr class="ixi" hidden ')
        assert 'href="https://www.example.com/buy"' in row
    assert 'data-link="https://decks.arcana.land/test-deck/"' in found[1]


def test_a_row_has_every_name_and_uuid_that_leads_to_its_deck(
    export: Path, tmp_path: Path
) -> None:
    make_names(
        export,
        decks={UUID: "new"},
        names={"old": UUID, "twin": UUID, "new": UUID},
        merged={MERGED: UUID},
    )
    site = build(export, tmp_path, None)
    (row,) = rows(site)
    assert 'data-names="new old twin"' in row
    button = f'data-wish="{UUID} {MERGED}"'
    assert button in row
    assert button in (site / "new" / "index.html").read_text()


def test_without_names_a_deck_is_linked_by_its_uuid(export: Path, tmp_path: Path) -> None:
    (row,) = rows(build(export, tmp_path, None))
    assert f'data-link="https://decks.arcana.land/id/{UUID}/"' in row
    assert 'data-names=""' in row


def test_a_row_without_a_buy_link_has_none(export: Path, tmp_path: Path) -> None:
    make_record(export, manifest=re.sub(r"(?m)^links = .*\n", "", MANIFEST))
    (row,) = rows(build(export, tmp_path, None))
    assert '<td class="c-buy"></td>' in row


def test_the_buttons_are_hidden_until_the_script_runs(export: Path, tmp_path: Path) -> None:
    site = build(export, tmp_path, None)
    for page in (site / "wishlist" / "index.html", site / "id" / UUID / "index.html"):
        buttons = re.findall(r"<button[^>]*data-wish=[^>]*>", page.read_text())
        assert len(buttons) == 1
        assert buttons[0].endswith(" hidden>")
    assert "data-wish" not in (site / "index.html").read_text()


def test_search_engines_are_kept_off_the_list(export: Path, tmp_path: Path) -> None:
    site = build(export, tmp_path, None)
    robots = '<meta name="robots" content="noindex">'
    assert [p.parent.name for p in site.rglob("*.html") if robots in p.read_text()] == [
        "wishlist"
    ]
    assert "wishlist" not in (site / "sitemap.xml").read_text()


def test_no_deck_can_have_its_name(export: Path, tmp_path: Path) -> None:
    make_names(export, reserved=["about", "id", "submit"])
    with pytest.raises(SiteError, match="doesn't reserve wishlist"):
        build(export, tmp_path, None)


def test_the_header_has_a_heart_and_no_text_link(export: Path, tmp_path: Path) -> None:
    site = build(export, tmp_path, None)
    for page in site.rglob("*.html"):
        header = page.read_text().split("<header")[1].split("</header>")[0]
        (link,) = re.findall(r'<a [^>]*href="/wishlist/"[^>]*>', header)
        assert 'class="wanted"' in link
        assert "aria-label=" in link
        assert ("aria-current" in link) is (page.parent.name == "wishlist")


def test_the_empty_state_waits_for_the_script(export: Path, tmp_path: Path) -> None:
    site = build(export, tmp_path, None)
    html = (site / "wishlist" / "index.html").read_text()
    assert '<div class="dither" id="wish-art" aria-hidden="true" hidden></div>' in html
    css = (site / "_" / "static" / "site.css").read_text()
    images = re.findall(r'url\("(dither/[^"]+)"\)', css)
    assert len(images) == 3
    for image in images:
        assert (site / "_" / "static" / image).is_file(), image
