"""The names on the page of a deck that shows neither art nor colors."""

import re
from pathlib import Path

import pytest

from cardstock.art import join
from cardstock.commentary import read_commentaries
from cardstock.content import Content
from cardstock.curated import Curated
from cardstock.inputs import read_export
from cardstock.look import Look
from cardstock.render import Site
from tests.conftest import MANIFEST, UUID, make_esoterica, make_full_deck, make_record

RWS = "8c5dff9f-aa7b-4e6f-9eb8-0d59abce32e9"


def roster(tmp_path: Path, tables: str = "", pattern: str = "rider-waite-smith") -> str:
    """The roster of a bare deck whose manifest ends with `tables`."""
    export = tmp_path / "export"
    make_full_deck(export, tmp_path / "ref", RWS, "rws", "rider-waite-smith")
    manifest = MANIFEST.split("[cards.")[0].replace("rider-waite-smith", pattern)
    record = make_record(export, manifest=manifest + tables)
    (record / "surrogate/major_arcana/00.toml").write_text("")
    e = read_export(export)
    commentaries = read_commentaries(make_esoterica(tmp_path / "esoterica"))
    out = tmp_path / "site"
    Site(
        e,
        join(list(e.decks), None),
        Content(None),
        Look(None),
        Curated(card_pages=RWS),
        commentaries,
    ).write(out)
    assert "roster" not in (out / "id" / RWS / "index.html").read_text()  # it shows its cards
    html = (out / "id" / UUID / "index.html").read_text()
    return html.split('<div class="cards roster">')[1].split("<aside")[0]


def majors(html: str) -> dict[str, str]:
    """Each major's text by its numeral, without tags."""
    items = re.findall(r'<li><span class="num">([^<]*)</span>(.*?)</li>', html)
    return {number: re.sub(r"<[^>]+>", "", name) for number, name in items}


def row(html: str, label: str) -> str:
    return re.sub(r"<[^>]+>", "", html.split(f"<dt>{label}</dt>")[1].split("</dd>")[0])


def test_a_standard_deck_lists_its_majors_suits_and_courts(tmp_path: Path) -> None:
    html = roster(tmp_path)
    assert len(majors(html)) == 22
    assert row(html, "Suits") == "Wands, Cups, Swords, Pentacles"
    assert row(html, "Courts") == "Page, Knight, Queen, King"
    assert "canon" not in html
    assert "<dt>Pips</dt>" not in html
    assert "<dt>Extra rank</dt>" not in html
    assert "<h3>" not in html


def test_a_renamed_major_has_its_usual_name_too(tmp_path: Path) -> None:
    html = roster(
        tmp_path,
        """
[cards]
"major_arcana.00" = { name = "Fool" }
"major_arcana.12" = { name = "Hangman" }
"major_arcana.22" = { name = "Extra" }
""",
    )
    names = majors(html)
    assert names["0"] == "Fool"  # only the article differs
    assert names["XII"] == "Hangman (The Hanged Man)"
    assert '<a href="/major/12/">Hangman' in html


def test_a_renamed_suit_or_rank_is_named_once(tmp_path: Path) -> None:
    html = roster(
        tmp_path,
        """
[suits.cups]
name = "Honey Pots"
[ranks.page]
name = "Princess"
""",
    )
    assert row(html, "Suits") == "Wands, Honey Pots (Cups), Swords, Pentacles"
    assert row(html, "Courts") == "Princess (Page), Knight, Queen, King"
    assert html.count("Honey Pots") == 1
    assert "<dt>Pips</dt>" not in html


def test_a_renamed_pip_adds_a_row(tmp_path: Path) -> None:
    html = roster(tmp_path, '[ranks.ace]\nname = "One"\n')
    assert row(html, "Pips").startswith("One (Ace), Two, Three")


def test_an_extra_rank_has_its_own_row_and_is_not_a_court(tmp_path: Path) -> None:
    suit = tmp_path / "export" / "records" / UUID[:2] / UUID / "surrogate/minor_arcana/cups"
    suit.mkdir(parents=True)
    (suit / "palace.toml").write_text("")
    html = roster(tmp_path, '[ranks.palace]\nname = "Palace"\n')
    assert row(html, "Courts") == "Page, Knight, Queen, King"
    assert row(html, "Extra rank") == "Palace"


def test_minors_with_their_own_names_are_listed_by_suit(tmp_path: Path) -> None:
    html = roster(
        tmp_path,
        """
[suits.pentacles]
name = "Disks"
[cards]
"minor_arcana.pentacles.ace" = { name = "Ace of Disks" }
"minor_arcana.pentacles.two" = { name = "Change" }
""",
    )
    assert re.findall(r"<h3>([^<]+)</h3>", html) == ["Disks"]
    listed = html.split("<h3>Disks</h3>")[1]
    assert listed.count("<li>") == 1
    assert '<a href="/minor/pentacles/two/">Change <span class="canon">(Two)</span>' in listed


@pytest.mark.parametrize("named", [True, False])
def test_a_card_is_compared_by_its_seat_and_not_its_number(tmp_path: Path, named: bool) -> None:
    tables = '[cards."major_arcana.08"]\nname = "Justice"\n' if named else ""
    names = majors(roster(tmp_path, tables, "tarot-de-marseille"))
    assert names["VIII"] == ("Justice" if named else "(Justice)")  # never Strength


def test_an_unknown_tradition_gets_the_decks_names_alone(tmp_path: Path) -> None:
    html = roster(tmp_path, '[cards."major_arcana.12"]\nname = "Hangman"\n', "nobody-knows")
    assert majors(html)["XII"] == "Hangman"
    assert "<a " not in html


def test_a_card_without_a_name_by_design_says_so(tmp_path: Path) -> None:
    html = roster(tmp_path, '[cards."major_arcana.13"]\nunnamed = true\n', "tarot-de-marseille")
    assert majors(html)["XIII"] == "(unnamed)"
