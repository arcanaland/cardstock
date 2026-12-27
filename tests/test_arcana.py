from pathlib import Path

import pytest

from cardstock.arcana import PackageError, load_package, read_artwork
from cardstock.inputs import read_export
from tests.conftest import MANIFEST, OPEN, UUID, make_package


def test_load_package_reads_names_palettes_and_rights(export: Path, tmp_path: Path) -> None:
    deck = load_package(export / f"{UUID}.tarotdeck", tmp_path / "cache")
    assert deck.uuid == UUID
    assert deck.name == "Test Deck"
    assert deck.surrogate_for == OPEN
    assert deck.pattern == "land.arcana/pattern/rider-waite-smith"
    assert deck.buy == "https://www.example.com/buy"
    assert deck.rating == (("violence_fantasy", "mild"),)
    fool = deck.cards[0]
    assert (fool.key, fool.name, fool.number) == ("major_arcana.00", "The Fool", "0")
    assert [s.hex for s in fool.swatches] == ["#f8e450", "#d1dbe4", "#352717"]
    assert sum(s.weight for s in fool.swatches) == pytest.approx(1)
    lovers = next(c for c in deck.cards if c.key == "major_arcana.06")
    assert lovers.rating == (("sex_nudity", "mild"),)
    assert lovers.swatches == ()
    assert [s.key for s in deck.sections] == [
        "major_arcana",
        "wands",
        "cups",
        "swords",
        "pentacles",
    ]
    assert len(deck.cards) == 78


def test_unzip_is_cached_by_content(export: Path, tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    load_package(export / f"{UUID}.tarotdeck", cache)
    load_package(export / f"{UUID}.tarotdeck", cache)
    assert len(list(cache.iterdir())) == 1


def test_a_corrupt_package_stops_the_build_naming_the_file(tmp_path: Path) -> None:
    bad = tmp_path / "bad.tarotdeck"
    bad.write_bytes(b"not a zip")
    with pytest.raises(PackageError, match="bad.tarotdeck"):
        load_package(bad, tmp_path / "cache")


def test_read_export_reads_source(export: Path, tmp_path: Path) -> None:
    e = read_export(export, tmp_path / "cache")
    assert e.source == "abc1234"
    assert [d.uuid for d in e.decks] == [UUID]


def test_an_empty_export_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="no .tarotdeck"):
        read_export(tmp_path, tmp_path / "cache")


def test_a_deck_without_an_identifier_is_refused(tmp_path: Path) -> None:
    line = f'identifier = "land.arcana.decks/deck/{UUID}"\n'
    assert line in MANIFEST
    package = make_package(tmp_path / "anonymous.tarotdeck", MANIFEST.replace(line, ""))
    with pytest.raises(PackageError, match="anonymous.tarotdeck"):
        load_package(package, tmp_path / "cache")
    (tmp_path / "deck.toml").write_text(MANIFEST.replace(line, ""))
    assert read_artwork(tmp_path) is None


def test_a_french_template_does_not_take_english_ranks(tmp_path: Path) -> None:
    """Marseille names its suits and courts in French, but not its pips."""
    french = """
[minor_arcana]
name_template = "{rank} de {suit}"

[suits]
wands = { name = "Baton" }

[ranks]
king = { name = "Roy" }
"""
    manifest = MANIFEST.replace(
        'version = "1"\n',
        'version = "1"\nmetadata_language = "en"\nartwork_language = ["fr-1694acad"]\n',
    )
    package = make_package(tmp_path / "marseille.tarotdeck", manifest + french)
    names = {c.key: c.name for c in load_package(package, tmp_path / "cache").cards}
    assert names["minor_arcana.wands.two"] == "Two of Wands"
    assert names["minor_arcana.wands.king"] == "Roy de Baton"
