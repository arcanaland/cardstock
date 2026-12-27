import re
from pathlib import Path

import pytest
from markupsafe import Markup

import cardstock
from cardstock.content import CONTENT, TAG, Content, inline, markdown
from cardstock.render import SORTS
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
    assert "[missing submit.md]" in Content(None).page("submit").html


def test_the_committed_content_is_what_renders() -> None:
    assert CONTENT.is_dir()
    for name in ("about", "submit"):
        assert "[missing" not in Content().page(name).html


def test_strings_lists_exactly_the_strings_the_site_uses() -> None:
    """So a string nobody has written is always there to be found, tagged."""
    package = Path(cardstock.__file__).parent
    templates = "".join(p.read_text() for p in (package / "templates").glob("*.html"))
    used = set(re.findall(r"""copy\.(?:string|label)\(["']([\w-]+)["']\)""", templates))
    # The keys that are not written out in a template
    used |= {f"index-sort-{s}" for s in SORTS} | {"index-group-palette"}
    assert used == set(STRINGS)


def test_a_slot_is_filled_only_as_its_own_paragraph() -> None:
    slots = {"button": Markup("<a>go</a>")}
    assert (
        markdown("one\n\n{{ button }}\n\ntwo", slots).html
        == "<p>one</p>\n<a>go</a>\n<p>two</p>"
    )
    assert "<a>" not in markdown("press {{ button }} now", slots).html
    assert "[unknown slot buton]" in markdown("{{ buton }}", slots).html
