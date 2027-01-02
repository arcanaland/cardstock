"""The card pages, and the meanings in the lightbox."""

import re
from pathlib import Path

import pytest

from cardstock.arcana import CANONICAL_CARDS, Deck, PackageError, seat
from cardstock.art import join
from cardstock.commentary import read_commentaries
from cardstock.content import Content
from cardstock.curated import Curated
from cardstock.inputs import read_export
from cardstock.look import Look
from cardstock.naming import Named, _renamed, name_parts, other_names, whole_names
from cardstock.render import Site, SiteError
from cardstock.strings import STRINGS
from cardstock.urls import SITE, card_url
from tests.conftest import SURROGATE, UUID, make_esoterica, make_full_deck, make_names

RWS_PATTERN = "land.arcana/pattern/rider-waite-smith"
RWS = "8c5dff9f-aa7b-4e6f-9eb8-0d59abce32e9"
CURATED = Curated(card_pages=RWS)
MARSEILLE = "11111111-1111-4111-8111-111111111111"
ODD = "22222222-2222-4222-8222-222222222222"


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Built once: three decks with art, one of them of a pattern nobody knows."""
    tmp = tmp_path_factory.mktemp("cards")
    export, reference = tmp / "export", tmp / "ref"
    make_full_deck(export, reference, RWS, "rws", "rider-waite-smith")
    make_full_deck(export, reference, MARSEILLE, "marseille", "tarot-de-marseille")
    make_full_deck(export, reference, ODD, "odd", "nobody-knows")
    decks = {RWS: "rws", MARSEILLE: "marseille", ODD: "odd"}
    make_names(export, decks=decks, names={name: uuid for uuid, name in decks.items()})
    e = read_export(export)
    commentaries = read_commentaries(make_esoterica(tmp / "esoterica"))
    out = tmp / "site"
    joined = join(list(e.decks), reference)
    Site(e, joined, Content(None), Look(None), CURATED, commentaries).write(out)
    return out


def page(site: Path, path: str) -> str:
    return (site / path.strip("/") / "index.html").read_text()


def template(html: str, key: str) -> str:
    return html.split(f'<template data-text="{key}">')[1].split("</template>")[0]


def test_every_card_has_a_page_at_its_id(site: Path) -> None:
    assert card_url("major_arcana.00") == "/major/00/"
    assert card_url("minor_arcana.wands.ace") == "/minor/wands/ace/"
    for key in CANONICAL_CARDS:
        assert f"Light of {key}." in page(site, card_url(key))


def test_only_the_rider_waite_smith_page_hides_its_name(site: Path) -> None:
    assert '<h1 class="sr">' in page(site, "/rws/")
    assert 'class="wrap hero"' not in page(site, "/rws/")
    assert '<div class="wrap hero"><h1>' in page(site, "/marseille/")


def test_a_majors_page_has_its_numeral(site: Path) -> None:
    def heading(key: str) -> str:
        return page(site, card_url(key)).split("<article>")[1].split("<h1>")[0].strip()

    assert heading("major_arcana.00") == '<span class="num">0</span>'
    assert heading("major_arcana.12") == '<span class="num">XII</span>'
    assert heading("minor_arcana.wands.ace") == ""


def test_the_art_has_its_size_and_colors_before_it_loads(site: Path) -> None:
    art = page(site, "/minor/wands/nine/").split('<div class="art">')[1].split(">")[0]
    assert 'width="6" height="10"' in art
    assert 'style="background:linear-gradient(180deg,' in art


def test_the_sitemap_lists_each_page_by_its_canonical_url(site: Path) -> None:
    urls = re.findall(r"<loc>([^<]+)</loc>", (site / "sitemap.xml").read_text())
    assert len(urls) == len(set(urls))
    assert {f"{SITE}{card_url(key)}" for key in CANONICAL_CARDS} < set(urls)
    unlisted = {site / "404.html", site / "wishlist" / "index.html"}
    written = set(site.rglob("*.html")) - unlisted
    assert {site / url.removeprefix(f"{SITE}/") / "index.html" for url in urls} == written
    for url in urls:
        html = page(site, url.removeprefix(SITE))
        assert re.findall(r'<link rel="canonical" href="([^"]+)"', html) == [url]
        assert re.findall(r'<meta property="og:url" content="([^"]+)"', html) == [url]


def test_a_card_is_described_by_its_keywords(site: Path) -> None:
    html = page(site, "/major/16/")
    assert '<meta name="description" content="one major_arcana.16, two">' in html
    assert '<meta property="og:description" content="one major_arcana.16, two">' in html
    assert '<meta property="og:type" content="article">' in html


def test_only_the_title_tag_uses_the_card_title_pattern(
    export: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(STRINGS, "card-page-title", "Before {card} After")
    make_full_deck(export, tmp_path / "ref", RWS, "rws", "rider-waite-smith")
    manifest = export / "records" / RWS[:2] / RWS / "deck.toml"
    manifest.write_text(manifest.read_text() + '[cards."major_arcana.16"]\nname = "Tower"\n')
    e = read_export(export)
    commentaries = read_commentaries(make_esoterica(tmp_path / "esoterica"))
    out = tmp_path / "site"
    Site(e, join(list(e.decks), None), Content(None), Look(None), CURATED, commentaries).write(
        out
    )
    html = page(out, "/major/16/")
    assert "<title>Before Tower After | Arcana Land</title>" in html
    assert "<h1>Tower</h1>" in html
    assert '<meta property="og:title" content="Tower">' in html


def test_a_page_shows_both_sources_apart(site: Path) -> None:
    mcelroy, waite = page(site, "/minor/cups/queen/").split('<section class="waite">')
    assert "Meanings by" in mcelroy
    assert "First of" not in mcelroy
    assert "<p>First of minor_arcana.cups.queen.</p><p>Second.</p>" in waite
    assert "<h2>A Potential Future (Reversed)</h2><p>Turned.</p>" in waite
    assert "The Pictorial Key to the Tarot by <a" in waite
    assert "The Printed Heading" in mcelroy
    assert "For the Cups" in mcelroy
    assert "Water things." in mcelroy
    assert "Never shown." not in mcelroy + waite


def test_previous_and_next_stop_at_the_ends(site: Path) -> None:
    first, last = page(site, "/major/00/"), page(site, "/minor/pentacles/king/")
    assert 'rel="prev"' not in first
    assert 'rel="next" href="/major/01/"' in first
    assert 'rel="next"' not in last
    assert 'rel="next" href="/minor/wands/ace/"' in page(site, "/major/21/")


def test_a_minor_links_its_rank_in_the_other_suits(site: Path) -> None:
    ranks = page(site, "/minor/cups/queen/").split('<nav class="cardnav">')[1].split("<ul>")[1]
    assert re.findall(r'href="([^"]+)"', ranks.split("</ul>")[0]) == [
        "/minor/wands/queen/",
        "/minor/swords/queen/",
        "/minor/pentacles/queen/",
    ]


def test_other_decks_show_the_same_card_not_the_same_number(site: Path) -> None:
    strength = page(site, "/major/08/").split('<section class="others">')[1]
    assert re.findall(r'<a href="([^"]+)"', strength) == ["/marseille/#major_arcana.11"]
    assert '<span class="num">XI</span> ' in strength
    assert "Strength is VIII in the Rider-Waite-Smith tradition but XI in the" in strength
    fool = page(site, "/major/00/").split('<section class="others">')[1]
    assert 'href="/marseille/#major_arcana.00"' in fool
    assert "popover" not in fool


def test_other_decks_open_in_a_lightbox(site: Path) -> None:
    html = page(site, "/major/08/")
    assert html.count('<dialog id="lb"') == 1
    assert "lightbox.js" in html
    tile = html.split('<section class="others">')[1]
    assert 'data-card="major_arcana.11"' in tile
    assert 'data-meta="By A. Artist"' in tile
    assert "<template" not in html


def names_on(site: Path, path: str) -> str:
    html = page(site, path)
    if '<section class="names">' not in html:
        return ""
    return html.split('<section class="names">')[1].split("</section>")[0]


def test_a_page_lists_what_other_decks_call_the_card(tmp_path: Path) -> None:
    export, reference = tmp_path / "export", tmp_path / "ref"
    make_full_deck(export, reference, RWS, "rws", "rider-waite-smith")
    make_full_deck(export, reference, MARSEILLE, "marseille", "tarot-de-marseille")
    make_full_deck(export, reference, ODD, "odd", "thoth")
    edit = {
        MARSEILLE: """
[cards."major_arcana.00"]
name = "Fool"
[cards."major_arcana.12"]
name = "Hangman"
[cards."major_arcana.01"]
name = "the Magus"
[cards."major_arcana.11"]
name = "La Force"
[cards."major_arcana.16"]
name = "THE TOWER"
""",
        ODD: """
[suits.cups]
name = "Honey Pots"
[cards."major_arcana.01"]
name = "The Magus"
[cards."major_arcana.02:juno"]
name = "Juno"
[cards."major_arcana.11"]
name = "la force"
[cards."minor_arcana.cups.two"]
name = "Love"
""",
    }
    for uuid, lines in edit.items():
        manifest = export / "records" / uuid[:2] / uuid / "deck.toml"
        manifest.write_text(manifest.read_text() + lines)
    variant = export / "records" / ODD[:2] / ODD / "surrogate/major_arcana/02.juno.toml"
    variant.write_text(SURROGATE)
    e = read_export(export)
    out = tmp_path / "site"
    commentaries = read_commentaries(make_esoterica(tmp_path / "esoterica"))
    # Without art, as names need none
    Site(e, join(list(e.decks), None), Content(None), Look(None), CURATED, commentaries).write(
        out
    )

    strength = names_on(out, "/major/08/")
    assert re.findall(r"<b>([^<]+)</b>", strength) == ["La Force"]  # one name, however written
    assert f'href="/id/{MARSEILLE}/#major_arcana.11"' in strength
    assert f'href="/id/{ODD}/#major_arcana.11"' in strength
    assert "<b>The Magus</b>" in names_on(out, "/major/01/")
    juno = names_on(out, "/major/02/")
    assert f'<b>Juno</b> <span><a href="/id/{ODD}/#major_arcana.02:juno">' in juno
    assert "(alt)" in juno
    assert "<b>Love</b>" in names_on(out, "/minor/cups/two/")
    ace = names_on(out, "/minor/cups/ace/")
    assert "<dd>Honey Pots</dd>" in ace  # one deck, so no number
    assert "<b>Ace of Honey Pots</b>" in ace.split("<details")[1]
    assert names_on(out, "/minor/wands/ace/") == ""
    assert names_on(out, "/major/16/") == ""  # only the capitals differ
    assert names_on(out, "/major/00/") == ""  # only the article differs
    assert "<b>Hangman</b>" in names_on(out, "/major/12/")


@pytest.mark.parametrize("pattern", ["tarot-de-marseille", "thoth"])
@pytest.mark.parametrize(
    ("eleven", "strength"), [("Strength", []), ("Fortitude", ["Fortitude"])]
)
def test_justice_and_strength_are_not_names_for_each_other(
    tmp_path: Path, pattern: str, eleven: str, strength: list[str]
) -> None:
    """Justice at 8 is another seating, not another name for the card that is usually there."""
    export, reference = tmp_path / "export", tmp_path / "ref"
    make_full_deck(export, reference, RWS, "rws", "rider-waite-smith")
    make_full_deck(export, reference, ODD, "odd", pattern)
    with (export / "records" / ODD[:2] / ODD / "deck.toml").open("a") as f:
        f.write(f"""
[cards]
"major_arcana.08" = {{ name = "Justice" }}
"major_arcana.11" = {{ name = "{eleven}" }}
""")
    decks = {d.uuid: d for d in read_export(export).decks}

    def names(key: str) -> list[str]:
        return [n.name for n in other_names(key, decks[RWS], decks.values(), lambda d: d.uuid)]

    assert names("major_arcana.08") == strength
    assert names("major_arcana.11") == []


THOTH_COURTS = """
[ranks]
page = { name = "Princess" }
knight = { name = "Prince" }
king = { name = "Knight" }
"""


def parts(
    tmp_path: Path, key: str, *edits: tuple[str, str]
) -> dict[str, list[tuple[str, int]]]:
    """A minor's rows when each other deck has a pattern and some lines of its own."""
    return {
        row: [(n.name, n.decks) for n in names]
        for row, names in name_parts(key, *renamed_decks(tmp_path, *edits))
    }


def renamed_decks(tmp_path: Path, *edits: tuple[str, str]) -> tuple[Deck, list[Deck]]:
    export, reference = tmp_path / "export", tmp_path / "ref"
    make_full_deck(export, reference, RWS, "rws", "rider-waite-smith")
    for i, (pattern, lines) in enumerate(edits):
        uuid = f"{i:08}-1111-4111-8111-111111111111"
        make_full_deck(export, reference, uuid, f"deck-{i}", pattern)
        with (export / "records" / uuid[:2] / uuid / "deck.toml").open("a") as f:
            f.write(lines)
    decks = list(read_export(export).decks)
    return next(d for d in decks if d.uuid == RWS), decks


def suit(name: str) -> tuple[str, str]:
    return "rider-waite-smith", f'[suits.cups]\nname = "{name}"\n'


def test_a_minors_names_are_counted_by_part(tmp_path: Path) -> None:
    title = '[cards."minor_arcana.cups.two"]\nname = "Love"\n'
    edits = [suit("Songs"), suit("Bowls"), suit("songs"), ("thoth", THOTH_COURTS + title)]
    rows = parts(tmp_path, "minor_arcana.cups.two", *edits)
    assert rows == {"names-suit": [("Songs", 2), ("Bowls", 1)]}


def test_a_minors_ranks_come_before_its_suits(tmp_path: Path) -> None:
    both = "thoth", THOTH_COURTS + suit("Songs")[1]
    assert list(parts(tmp_path, "minor_arcana.cups.page", both)) == ["names-rank", "names-suit"]


def test_a_minors_whole_names_come_with_their_decks(tmp_path: Path) -> None:
    title = '[cards."minor_arcana.cups.two"]\nname = "Love"\n'
    edits = [suit("Songs"), ("thoth", THOTH_COURTS + title), ("thoth", title)]
    rws, decks = renamed_decks(tmp_path, *edits)

    def whole(key: str) -> list[tuple[str, list[str]]]:
        others = other_names(key, rws, decks, lambda d: d.uuid)
        found = whole_names(key, rws, decks, others)
        return [(n.name, [d.deck for d in n.decks]) for n in found]

    assert whole("minor_arcana.cups.two") == [("Love", ["deck-1", "deck-2"])]
    assert whole("minor_arcana.cups.three") == []  # Three of Songs is a suit and a rank
    assert whole("minor_arcana.cups.king") == []


def test_a_suits_name_is_never_a_cards_name(tmp_path: Path) -> None:
    """libarcana doesn't mix languages, so a deck with a Coupe can have an Ace of Cups."""
    template = '[minor_arcana]\nname_template = "{rank} de {suit}"\n'
    coupe = "tarot-de-marseille", template + suit("Coupe")[1]
    rws, decks = renamed_decks(tmp_path, coupe)
    key = "minor_arcana.cups.ace"
    assert other_names(key, rws, decks, lambda d: d.uuid) == []
    rows = dict(name_parts(key, rws, decks))
    assert [n.name for n in rows["names-suit"]] == ["Coupe"]


def test_a_borrowed_court_counts_whatever_the_pattern(tmp_path: Path) -> None:
    decks = [("thoth", THOTH_COURTS), ("rider-waite-smith", THOTH_COURTS), ("thoth", "")]
    rows = parts(tmp_path, "minor_arcana.wands.king", *decks)
    assert rows == {"names-rank": [("Knight", 2)]}


def test_a_row_has_only_the_most_used_names(tmp_path: Path) -> None:
    names = ["G", "F", "E", "D", "C", "B", "G"]
    rows = parts(tmp_path, "minor_arcana.cups.ace", *map(suit, names))
    assert rows == {"names-suit": [("G", 2), ("B", 1), ("C", 1), ("D", 1), ("E", 1)]}


def renaming(tmp_path: Path, pattern: str) -> str:
    """The page of a deck that renames some of its cards."""
    export, reference = tmp_path / "export", tmp_path / "ref"
    make_full_deck(export, reference, RWS, "rws", "rider-waite-smith")
    make_full_deck(export, reference, ODD, "odd", pattern)
    record = export / "records" / ODD[:2] / ODD
    with (record / "deck.toml").open("a") as f:
        f.write("""
[suits.cups]
name = "Honey Pots"
[ranks.page]
name = "Princess"
[cards]
"major_arcana.00" = { name = "Fool" }
"major_arcana.02" = { name = "The Popess" }
"major_arcana.02:juno" = { name = "Juno" }
"major_arcana.13" = { unnamed = true }
""")
    for variant in ("02.juno", "02.other", "19.other"):
        (record / "surrogate/major_arcana" / f"{variant}.toml").write_text(SURROGATE)
    e = read_export(export)
    out = tmp_path / "site"
    commentaries = read_commentaries(make_esoterica(tmp_path / "esoterica"))
    joined = join(list(e.decks), None)
    Site(e, joined, Content(None), Look(None), CURATED, commentaries).write(out)
    return page(out, f"/id/{ODD}/")


def captions(html: str) -> dict[str, str]:
    """What's under each card."""
    found = re.findall(
        r'<figure class="card" id="([^"]+)">.*?<figcaption>(.*?)</figcaption>', html, re.DOTALL
    )
    return {key: re.sub(r"<[^>]+>", "", caption) for key, caption in found}


def test_a_renamed_major_has_its_usual_name_too(tmp_path: Path) -> None:
    under = captions(renaming(tmp_path, "rider-waite-smith"))
    assert under["major_arcana.00"] == "Fool"  # only the article differs
    assert under["major_arcana.01"] == "The Magician"
    assert under["major_arcana.02"] == "The Popess (The High Priestess)"
    assert under["major_arcana.02:juno"] == "Juno (The High Priestess)"
    assert under["major_arcana.02:other"] == "The Popess (alt)"  # never both
    assert under["major_arcana.19:other"] == "The Sun (alt)"
    assert under["major_arcana.13"] == "(unnamed)"
    assert under["minor_arcana.cups.two"].endswith("Two of Honey Pots")


def test_the_details_list_what_a_deck_renames(tmp_path: Path) -> None:
    html = renaming(tmp_path, "rider-waite-smith")
    row = html.split("<dt>Renamed</dt><dd>")[1].split("</dd>")[0]
    lines = re.findall(r"<li>(.*?)</li>", row)
    assert [re.sub(r"<[^>]+>", "", line) for line in lines] == [
        "II The Popess (The High Priestess)",
        "Honey Pots (Cups)",
        "Princess (Page)",
    ]
    assert '<a href="#major_arcana.02">The Popess</a>' in lines[0]
    assert '<a href="#cups">Honey Pots</a>' in lines[1]
    assert "<a " not in lines[2]  # no one card to link to
    assert 'id="cups"' in html
    assert html.index("<dt>Renamed</dt>") < html.index("<dt>Variants</dt>")


@pytest.mark.parametrize(
    ("majors", "lines"),
    [
        (0, None),
        (7, [*(f"New {n} (Old {n})" for n in range(7)), "Honey Pots (Cups)"]),
        (8, ["8 majors", "Honey Pots (Cups)"]),
    ],
)
def test_many_renamed_majors_are_only_counted(majors: int, lines: list[str] | None) -> None:
    others = [Named("Honey Pots", "Cups")] if majors else []
    found = _renamed([Named(f"New {n}", f"Old {n}") for n in range(majors)], others)
    if lines is None:
        assert found is None
        return
    assert found is not None
    texts = [re.sub(r"<[^>]+>", "", li) for li in re.findall(r"<li>(.*?)</li>", found)]
    assert texts == lines


@pytest.mark.parametrize("pattern", ["tarot-de-marseille", "thoth"])
def test_another_traditions_names_stand_alone(tmp_path: Path, pattern: str) -> None:
    html = renaming(tmp_path, pattern)
    assert "<dt>Renamed</dt>" not in html
    under = captions(html)
    assert under["major_arcana.02"] == "The Popess"
    assert under["major_arcana.02:juno"] == "Juno"
    assert under["major_arcana.02:other"] == "The Popess (alt)"
    assert under["major_arcana.13"] == "(unnamed)"


def test_the_lightbox_shows_the_text_written_for_the_card(site: Path) -> None:
    justice = template(page(site, "/marseille/"), "major_arcana.08")
    assert "Light of major_arcana.11." in justice
    assert 'href="/major/11/"' in justice
    note = (
        "Justice is XI in the Rider-Waite-Smith tradition but VIII in the Marseille tradition."
    )
    assert note in justice
    assert "tradition" not in template(page(site, "/rws/"), "major_arcana.08")


def test_a_deck_page_links_each_name_to_its_card(site: Path) -> None:
    def caption(html: str, key: str) -> str:
        return html.split(f'<figure class="card" id="{key}">')[1].split("</figure>")[0]

    marseille = page(site, "/marseille/")
    assert '<a href="/major/11/">' in caption(marseille, "major_arcana.08")
    assert '<a href="/minor/cups/ace/">' in caption(marseille, "minor_arcana.cups.ace")
    assert "<a " not in caption(page(site, "/odd/"), "major_arcana.08")


def test_an_unknown_pattern_gets_no_meanings(site: Path) -> None:
    html = page(site, "/odd/")
    assert '<dialog id="lb"' in html
    assert "<template" not in html
    assert "with-text" not in html


def test_the_nav_links_meanings_to_the_deck_the_pages_show(site: Path) -> None:
    current = '<a href="/rws/" aria-current="page">Meanings</a>'
    assert current in page(site, "/rws/")
    assert current in page(site, "/major/00/")
    assert '<a href="/rws/">Meanings</a>' in page(site, "/marseille/")


def test_a_shortened_card_path_redirects(site: Path) -> None:
    lines = (site / "_redirects").read_text().splitlines()
    assert "/major /rws/ 302" in lines
    assert "/minor/cups /rws/ 302" in lines


def test_without_commentaries_there_are_no_card_pages(export: Path, tmp_path: Path) -> None:
    e = read_export(export)
    out = tmp_path / "site"
    Site(e, join(list(e.decks), None), Content(None), Look(None), CURATED).write(out)
    assert not (out / "major").exists()
    assert "Meanings" not in (out / "index.html").read_text()


def test_card_pages_need_the_deck_they_show(export: Path, tmp_path: Path) -> None:
    commentaries = read_commentaries(make_esoterica(tmp_path / "esoterica"))
    e = read_export(export)
    assert UUID != RWS
    with pytest.raises(SiteError, match=RWS):
        Site(e, join(list(e.decks), None), Content(None), Look(None), CURATED, commentaries)


def test_a_source_must_allow_redistribution(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="redistribution"):
        read_commentaries(make_esoterica(tmp_path, redistribution="none"))


def test_a_source_must_have_every_card(tmp_path: Path) -> None:
    path = make_esoterica(tmp_path) / "waite.toml"
    path.write_text(path.read_text().replace('text = "First of major_arcana.03', 'x_t = "'))
    with pytest.raises(PackageError, match=r"major_arcana\.03 has no text"):
        read_commentaries(tmp_path)


def test_both_sources_are_needed(tmp_path: Path) -> None:
    (make_esoterica(tmp_path) / "waite.toml").unlink()
    with pytest.raises(PackageError, match="waite"):
        read_commentaries(tmp_path)


def test_seat() -> None:
    thoth = "land.arcana/pattern/thoth"
    assert seat("major_arcana.08", thoth, RWS_PATTERN) == "major_arcana.11"
    assert seat("minor_arcana.cups.king", thoth, RWS_PATTERN) == "minor_arcana.cups.king"
    assert seat("major_arcana.08", None, RWS_PATTERN) == "major_arcana.08"
    assert seat("major_arcana.08", "x.example/pattern/y", RWS_PATTERN) is None
