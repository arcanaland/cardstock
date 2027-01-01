import re
from pathlib import Path

import pytest
from markupsafe import Markup

import cardstock
from cardstock.commentary import ADVICE, CORRESPONDENCES, DIVINATION, ROWS
from cardstock.content import CONTENT, TAG, Content, description, fill, inline, markdown
from cardstock.strings import STRINGS


def test_markdown_subset() -> None:
    p = markdown("---\ntitle: Hello\n---\n## Head\n\n- a *b*\n- `c`\n\n> q\n\n1. one\n")
    assert p.title == "Hello"
    assert p.html == (
        "<h2>Head</h2>\n<ul><li>a <em>b</em></li><li><code>c</code></li></ul>\n"
        "<blockquote><p>q</p></blockquote>\n<ol><li>one</li></ol>"
    )


def test_inline_escapes_and_links() -> None:
    assert inline("<b> & [x](https://e.x)") == (
        '&lt;b&gt; &amp; <a href="https://e.x" rel="noopener">x</a>'
    )


def test_a_backslash_keeps_a_character_as_it_is() -> None:
    assert inline(r"\*:･ﾟ✧\*:･ﾟ✧") == "*:･ﾟ✧*:･ﾟ✧"
    assert inline(r"`a\*b`") == r"<code>a\*b</code>"
    assert inline(r"[`a` \*b](https://e.x/a\_b)") == (
        '<a href="https://e.x/a_b" rel="noopener"><code>a</code> *b</a>'
    )


def test_a_link_goes_only_somewhere_safe() -> None:
    for url in ("javascript:alert`1`", "JavaScript:alert", "data:text/html,x"):
        assert "<a" not in inline(f"[x]({url})")


def test_a_description_has_paragraphs_and_lists_but_no_headings_or_slots() -> None:
    assert description("One\nline.\n\n- a\n- *b*\n") == (
        "<p>One line.</p>\n<ul><li>a</li><li><em>b</em></li></ul>"
    )
    assert description("# Big\n\n{{ slot }}") == "<p># Big</p>\n<p>{{ slot }}</p>"
    assert description("<script>") == "<p>&lt;script&gt;</p>"
    assert description("") == ""


def test_tagged_notes_are_placeholders_and_comments_vanish() -> None:
    assert inline(f"a<{TAG}>write me</{TAG}>b<!-- hidden -->c") == (
        'a<span class="ph">[write me]</span>bc'
    )


def test_strings_blank_present_and_missing(tmp_path: Path) -> None:
    c = Content(
        tmp_path, {"blank": "", "here": "Hello *you*", "note": f"<{TAG}>a note</{TAG}>"}
    )
    assert c.string("blank") == ""
    assert c.string("here") == "Hello <em>you</em>"
    assert c.label("here") == "Hello you"
    assert c.string("note") == '<span class="ph">[a note]</span>'
    assert c.label("note") == "[a note]"
    with pytest.raises(KeyError):
        c.string("gone")


def test_a_missing_page_is_a_placeholder(tmp_path: Path) -> None:
    assert "[missing about.md]" in Content(tmp_path).page("about").html
    assert "[missing about.md]" in Content(None).page("about").html


def test_the_committed_content_is_what_renders() -> None:
    assert CONTENT.is_dir()
    assert "[missing" not in Content().page("about").html


def test_strings_lists_exactly_the_strings_the_site_uses() -> None:
    """So a string nobody has written is always there to be found, tagged."""
    package = Path(cardstock.__file__).parent
    templates = "".join(p.read_text() for p in (package / "templates").glob("*.html"))
    used = set(re.findall(r"""copy\.(?:string|label)\(["']([\w-]+)["']\)""", templates))
    # The keys that are not written out in a template
    used |= {"deck-page-title", "deck-page-title-flip-through"}
    used |= {"deck-description", "deck-description-video"}
    used |= {"card-list-source", "card-list-source-note", "official-video", "card-list"}
    used |= {"flip-through", "personal-copy"}
    used |= {"nav-meanings", "reseated"}
    used |= {"reversed.text", "reversed_label"}
    used |= {"home-description", "about-description", "rider-waite-smith-description"}
    used |= {"card-page-title", "creator-video-credit"}
    used |= {"suits", "courts", "pips", "extra-rank"}
    used |= {"names-suit", "names-rank", "names-decks"}
    used |= {*ROWS, *ADVICE, *DIVINATION, *CORRESPONDENCES} - {"text"}  # it has no label
    used |= {f"family.{f}" for f in ("advice", "symbols", "divination", "correspondences")}
    used |= {"family.groups", "group.suits", "group.ranks", "group.all"}
    used |= {"group.classes.pip", "group.classes.court"}
    used |= {"group.arcana.major", "group.arcana.minor"}
    used |= {key for key in STRINGS if key.startswith("pattern.")}
    assert used == set(STRINGS)


def test_a_part_of_a_pattern_goes_when_its_value_is_missing() -> None:
    pattern = "{deck}[ by {artist}][ ({year})]. [Really]"
    shown = fill(pattern, deck="The [{year}] Deck", artist="A", year=None)
    assert shown == "The [{year}] Deck by A. [Really]"


def test_a_slot_is_filled_only_as_its_own_paragraph() -> None:
    slots = {"button": Markup("<a>go</a>")}
    assert (
        markdown("one\n\n{{ button }}\n\ntwo", slots).html
        == "<p>one</p>\n<a>go</a>\n<p>two</p>"
    )
    assert "<a>" not in markdown("press {{ button }} now", slots).html
    assert "[unknown slot buton]" in markdown("{{ buton }}", slots).html


def test_fine_print_is_only_what_is_between_the_fences() -> None:
    assert (
        markdown("one\n\n::: fine-print\ntwo\n\nthree\n:::\n\nfour").html
        == '<p>one</p>\n<div class="fine-print">\n<p>two</p>\n<p>three</p>\n</div>\n<p>four</p>'
    )


def test_a_signature_is_fenced_like_fine_print() -> None:
    html = markdown("::: signature\n**A** from B\n:::").html
    assert html == '<div class="signature">\n<p><strong>A</strong> from B</p>\n</div>'


def test_a_wrong_fence_is_noted() -> None:
    for src, note in (
        ("::: fine-print\n\none", "unclosed ::: fine-print"),
        ("::: fineprint\n\none", "unexpected ::: fineprint"),
        ("one\n\n:::", "unexpected :::"),
        ("::: signature\n\none", "unclosed ::: signature"),
    ):
        notes: list[str] = []
        assert f"[{note}]" in markdown(src, notes=notes).html
        assert notes == [note]
