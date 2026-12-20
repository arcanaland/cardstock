from pathlib import Path

from cardstock.strings import Copy, inline, markdown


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


def test_copy_comments_are_placeholders_and_others_vanish() -> None:
    assert inline("a<!-- copy: write me -->b<!-- hidden -->c") == (
        'a<span class="ph">[copy: write me]</span>bc'
    )


def test_strings_blank_present_and_missing(tmp_path: Path) -> None:
    (tmp_path / "strings.md").write_text("## blank\n\n## here\n\nHello *you*\n")
    c = Copy(tmp_path)
    assert c.string("blank") == ""
    assert c.string("here") == "Hello <em>you</em>"
    assert c.label("here") == "Hello you"
    assert "TODO(human): gone" in c.string("gone")
    assert c.label("gone") == "TODO(human): gone"


def test_a_missing_page_is_a_todo(tmp_path: Path) -> None:
    assert "TODO(human): write about.md" in Copy(tmp_path).page("about").html
    assert "TODO(human)" in Copy(None).page("submit").html
