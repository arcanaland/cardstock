"""`cardstock build` and what --strict refuses, and `serve --tuckbox`."""

import os
import sys
from pathlib import Path

import pytest

from cardstock import cli, content
from cardstock.cli import build, serve
from cardstock.content import TAG
from tests.conftest import MANIFEST, make_names, make_record


@pytest.fixture
def copy(tmp_path: Path) -> Path:
    d = tmp_path / "copy"
    d.mkdir()
    (d / "about.md").write_text("Words.\n")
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
    (copy / "about.md").write_text(text)
    assert run(export, copy) == 1
    assert "about/index.html: unwritten text: about.md" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("key", "page"),
    [
        ("index-headline", "index.html"),  # text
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
    (copy / "curated.toml").write_text('videos = ["thoth"]\n')
    assert run(export, copy, strict=False) == 1
    assert "curated.toml: 'thoth' is not a deck's UUID" in capsys.readouterr().err


def test_a_curated_deck_that_is_not_in_the_export_is_only_a_warning(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    missing = "99999999-9999-4999-8999-999999999999"
    (copy / "curated.toml").write_text(f'videos = ["{missing}"]\n')
    assert run(export, copy) == 0
    assert f"no deck {missing}" in capsys.readouterr().err


def test_a_bad_channels_file_fails_any_build(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_names(export)
    (copy / "channels.toml").write_text('[creator-vid]\nhandle = "Cave"\nchannel = "UC"\n')
    assert run(export, copy, strict=False) == 1
    assert "channels.toml: 'Cave' is not a handle" in capsys.readouterr().err


def test_a_creator_without_a_channel_is_only_a_warning(
    export: Path, copy: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    video = (
        '\n[[app."land.arcana.decks".videos]]\nurl = "https://youtu.be/creator-vid"\n'
        'posted_by = "creator"\nkind = "flip-through"\n'
    )
    make_record(export, manifest=MANIFEST + video)
    make_names(export)
    assert run(export, copy) == 0
    assert "channels.toml: no creator-vid" in capsys.readouterr().err


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    """What a tuckbox checkout has that `serve` looks at."""
    repo = tmp_path / "checkout"
    record = repo / "records" / "00" / "a-deck"
    record.mkdir(parents=True)
    for file in (repo / "decks.toml", repo / "merged.toml", record / "deck.toml"):
        file.write_text("")
    return repo


def fake_build(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    monkeypatch.setattr(cli, "TUCKBOX_BUILD", (sys.executable, "-c", code))


def test_an_export_of_a_checkout_has_its_source(
    checkout: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_build(monkeypatch, "import pathlib, sys; pathlib.Path(sys.argv[1]).mkdir()")
    out = tmp_path / "out"
    assert cli._export_tuckbox(checkout, out)
    assert (out / "SOURCE").is_file()


def test_a_failed_tuckbox_build_says_why(
    checkout: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    output = "a: version 1\n    valid: no diagnostics\nb: version 1\n    error[load] bad"
    fake_build(monkeypatch, f"print({output!r}); raise SystemExit(1)")
    assert not cli._export_tuckbox(checkout, tmp_path / "out")
    err = capsys.readouterr().err
    assert "b: version 1\n    error[load] bad\n" in err
    assert "a: version 1" not in err
    assert "tuckbox build failed" in err


@pytest.mark.parametrize("name", ["decks.toml", "records/00/a-deck/deck.toml"])
def test_an_edited_record_changes_the_stamp(checkout: Path, name: str) -> None:
    before = cli._stamp(cli._tuckbox_files(checkout))
    os.utime(checkout / name, (1, 1))
    assert cli._stamp(cli._tuckbox_files(checkout)) != before


def test_a_new_record_changes_the_stamp(checkout: Path) -> None:
    before = cli._stamp(cli._tuckbox_files(checkout))
    new = checkout / "records" / "01" / "another"
    new.mkdir(parents=True)
    (new / "deck.toml").write_text("")
    assert cli._stamp(cli._tuckbox_files(checkout)) != before


def test_a_file_deleted_while_looking_is_left_out(checkout: Path) -> None:
    assert cli._stamp([checkout / "gone.toml"]) == ()


def test_serve_refuses_a_directory_that_is_not_a_checkout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert serve(tuckbox=tmp_path) == 1
    assert "no decks.toml" in capsys.readouterr().err


def test_rebuilds_take_turns_in_two_directories(
    export: Path, copy: Path, tmp_path: Path
) -> None:
    site = cli.PingPong(tmp_path / "ping", tmp_path / "pong")

    def render(out: Path) -> int:
        return build(input=export, copy=copy, out=out)

    lives = []
    for words in ("First", "Second", "Third"):
        (copy / "about.md").write_text(words)
        assert site.rebuild(render)
        assert words in (site.live / "about/index.html").read_text()
        lives.append(site.live.name)
    assert lives == ["pong", "ping", "pong"]
    assert "Second" in (site.spare / "about/index.html").read_text()


def test_a_failed_rebuild_keeps_the_last_good_one(tmp_path: Path) -> None:
    site = cli.PingPong(tmp_path / "ping", tmp_path / "pong")
    assert site.rebuild(lambda _: 0)
    live = site.live
    assert not site.rebuild(lambda _: 1)
    assert site.live == live
