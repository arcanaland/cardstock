"""`cardstock build`, and what --strict refuses."""

from pathlib import Path

import pytest

from cardstock import content
from cardstock.cli import build
from cardstock.content import TAG
from tests.conftest import make_names


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    d = tmp_path / "copy"
    d.mkdir()
    for name in ("about", "submit"):
        (d / f"{name}.md").write_text("Words.\n")
    (d / "curated.toml").write_text("")
    return d


@pytest.fixture(autouse=True)
def written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every string written, whatever is still to write; and a cache of the test's own."""
    for key in content.STRINGS:
        monkeypatch.setitem(content.STRINGS, key, "Words")
    monkeypatch.chdir(tmp_path)


def run(export: Path, copy: Path, strict: bool = True) -> int:
    return build(input=export, copy=copy, out=copy.parent / "site", strict=strict)


def test_strict_passes_when_everything_is_written(export: Path, copy: Path) -> None:
    make_names(export)
    assert run(export, copy) == 0


def test_strict_needs_names(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(export, copy) == 1
    assert "no names.json" in capsys.readouterr().err
    assert run(export, copy, strict=False) == 0


def test_strict_refuses_a_missing_page(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    (copy / "about.md").unlink()
    assert run(export, copy) == 1
    assert "about/index.html: unwritten text: about.md" in capsys.readouterr().err
    assert run(export, copy, strict=False) == 0


@pytest.mark.parametrize(
    "text",
    [
        f"---\ntitle: <{TAG}>x</{TAG}>\n---\n",
        f"## <{TAG}>x</{TAG}>",
        f"1. <{TAG}>x</{TAG}>",
        f"> <{TAG}>x</{TAG}>",
        "{{ no-such-slot }}",
    ],
    ids=["title", "heading", "list", "quote", "slot"],
)
def test_strict_refuses_a_note_anywhere_in_a_page(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    make_names(export)
    (copy / "submit.md").write_text(text)
    assert run(export, copy) == 1
    assert "submit/index.html: unwritten text: submit.md" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("key", "page"),
    [
        ("index-group-palette", "index.html"),  # text
        ("copy-permalink", "test-deck/index.html"),  # an attribute
        ("not-found-text", "404.html"),
    ],
)
def test_strict_names_the_page_and_the_string(
    export: Path,
    copy: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    page: str,
) -> None:
    make_names(export)
    monkeypatch.setitem(content.STRINGS, key, f"<{TAG}>a note</{TAG}>")
    assert run(export, copy) == 1
    errors = [e for e in capsys.readouterr().err.splitlines() if e.startswith("error")]
    assert errors == [f"error: {page}: unwritten text: {key}"]


def test_strict_needs_curated(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    (copy / "curated.toml").unlink()
    assert run(export, copy) == 1
    assert "curated.toml: no such file" in capsys.readouterr().err
    assert run(export, copy, strict=False) == 0


def test_a_bad_curated_file_fails_any_build(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    (copy / "curated.toml").write_text('featured = ["thoth"]\n')
    assert run(export, copy, strict=False) == 1
    assert "curated.toml: 'thoth' is not a deck's UUID" in capsys.readouterr().err


def test_a_curated_deck_that_is_not_in_the_export_is_only_a_warning(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    missing = "99999999-9999-4999-8999-999999999999"
    (copy / "curated.toml").write_text(f'featured = ["{missing}"]\n')
    assert run(export, copy) == 0
    assert f"no deck {missing}" in capsys.readouterr().err
