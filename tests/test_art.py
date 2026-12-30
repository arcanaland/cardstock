from pathlib import Path

import pytest

from cardstock.arcana import Deck, load_record
from cardstock.art import join
from tests.conftest import MANIFEST, UUID, make_artwork, make_record


@pytest.fixture
def decks(export: Path) -> list[Deck]:
    return [load_record(export / "records" / UUID[:2] / UUID)]


def test_full_redistribution_shows_art(decks: list[Deck], tmp_path: Path) -> None:
    j = join(decks, make_artwork(tmp_path / "ref"))
    art = j.art[UUID]
    assert art.small == {"major_arcana.00": "/_/art/open/thumbnails/major_arcana/00.webp"}
    assert art.large == {"major_arcana.00": "/_/art/open/h900/major_arcana/00.jpg"}
    # h100 would need scaling up, so the thumbnail is made from the next root
    (source,) = art.thumbnails.values()
    assert source == tmp_path / "ref/open/h900/major_arcana/00.jpg"
    assert art.rights.attribution == "By A. Artist"
    assert art.download is None  # no index.json: no released package to link


def test_credits_come_from_the_record_and_the_licence_from_the_package(
    export: Path, tmp_path: Path
) -> None:
    credits = 'attribution = "From the record"\ncopyright = "© the record"\n'
    manifest = MANIFEST.replace('license = "CC0-1.0"\n', f'license = "CC0-1.0"\n{credits}')
    deck = load_record(make_record(export, manifest=manifest))
    reference = make_artwork(tmp_path / "ref")
    package = reference / "open" / "deck.toml"
    package.write_text(package.read_text().replace("CC0-1.0", "CC-BY-4.0"))

    rights = join([deck], reference).art[UUID].rights
    assert rights.attribution == "From the record"
    assert rights.copyright == "© the record"
    assert rights.license == "CC-BY-4.0"


@pytest.mark.parametrize("terms", [None, "none", "surrogate"])
def test_anything_but_full_gets_palettes(
    decks: list[Deck], tmp_path: Path, terms: str | None
) -> None:
    j = join(decks, make_artwork(tmp_path / "ref", redistribution=terms))
    assert UUID not in j.art
    assert "redistribution" in j.refused[UUID]


def test_a_missing_package_gets_palettes(decks: list[Deck], tmp_path: Path) -> None:
    (tmp_path / "ref").mkdir()
    assert "no such package" in join(decks, tmp_path / "ref").refused[UUID]


def test_a_package_without_images_gets_palettes(decks: list[Deck], tmp_path: Path) -> None:
    j = join(decks, make_artwork(tmp_path / "ref", images=False))
    assert j.refused[UUID].endswith("no image root")


def test_no_reference_checkout_means_no_art(decks: list[Deck]) -> None:
    j = join(decks, None)
    assert not j.art
    assert not j.refused
