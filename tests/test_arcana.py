from pathlib import Path

import pytest

from cardstock.arcana import PackageError, load_record, read_artwork
from cardstock.inputs import read_export
from tests.conftest import MANIFEST, OPEN, SURROGATE, UUID, make_record


def test_load_record_reads_names_palettes_and_rights(export: Path) -> None:
    deck = load_record(export / "records" / UUID[:2] / UUID)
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


def test_a_broken_record_stops_the_build_naming_the_folder(export: Path) -> None:
    broken = "11111111-1111-4111-8111-111111111111"
    make_record(export, broken, "not toml")
    with pytest.raises(PackageError, match=broken):
        read_export(export)


def test_two_records_with_one_identifier_are_refused(export: Path) -> None:
    make_record(export, "11111111-1111-4111-8111-111111111111", MANIFEST)
    with pytest.raises(PackageError, match="same identifier"):
        read_export(export)


def test_read_export_reads_source(export: Path) -> None:
    e = read_export(export)
    assert e.source == "abc1234"
    assert [d.uuid for d in e.decks] == [UUID]


def test_an_empty_export_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="no deck folders"):
        read_export(tmp_path)


def test_a_deck_without_an_identifier_is_refused(tmp_path: Path) -> None:
    line = f'identifier = "land.arcana.decks/deck/{UUID}"\n'
    assert line in MANIFEST
    record = make_record(tmp_path, manifest=MANIFEST.replace(line, ""))
    with pytest.raises(PackageError, match=UUID):
        load_record(record)
    assert read_artwork(record) is None


def test_a_variant_belongs_to_its_card(tmp_path: Path) -> None:
    entries = """
[cards."major_arcana.00:el_foolio"]
name = "El Foolio"

[cards."major_arcana.00:plain"]
unnumbered = true
"""
    record = make_record(tmp_path, manifest=MANIFEST + entries)
    for key in ("el_foolio", "plain"):
        (record / f"surrogate/major_arcana/00.{key}.toml").write_text(
            SURROGATE.replace("#f8e450", "#ff0000")
        )
    deck = load_record(record)
    assert len(deck.cards) == 78
    fool = deck.cards[0]
    assert fool.swatches[0].hex == "#f8e450"
    assert [(v.key, v.name, v.number) for v in fool.variants] == [
        ("major_arcana.00:el_foolio", "El Foolio", "0"),
        ("major_arcana.00:plain", "The Fool", ""),
    ]
    assert fool.variants[0].swatches[0].hex == "#ff0000"


def test_a_position_is_not_a_printed_number(tmp_path: Path) -> None:
    entries = """
[cards."major_arcana.22"]
name = "The Vision"

[cards."major_arcana.ram"]
name = "The Ram"
position = 30
"""
    record = make_record(tmp_path, manifest=MANIFEST + entries)
    for key in ("22", "ram"):
        (record / f"surrogate/major_arcana/{key}.toml").write_text(SURROGATE)
    cards = load_record(record).cards
    assert [(c.name, c.number) for c in cards[21:24]] == [
        ("The World", "21"),
        ("The Vision", "22"),
        ("The Ram", ""),
    ]


def test_a_default_variant_is_not_repeated(tmp_path: Path) -> None:
    entry = '[cards."major_arcana.01"]\ndefault_variant = "a"\n'
    record = make_record(tmp_path, manifest=MANIFEST + entry)
    for key in ("a", "b"):
        (record / f"surrogate/major_arcana/01.{key}.toml").write_text(SURROGATE)
    magician = load_record(record).cards[1]
    assert magician.swatches
    assert [v.key for v in magician.variants] == ["major_arcana.01:b"]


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
    record = make_record(tmp_path, manifest=manifest + french)
    names = {c.key: c.name for c in load_record(record).cards}
    assert names["minor_arcana.wands.two"] == "Two of Wands"
    assert names["minor_arcana.wands.king"] == "Roy de Baton"
