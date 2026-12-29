"""Art from the user's own deck library, which only `serve` can show."""

import inspect
from pathlib import Path
from typing import Self

import pytest
from PIL import Image

from cardstock import cli
from cardstock.arcana import Deck, load_record
from cardstock.art import join
from tests.conftest import MANIFEST, OPEN, UUID, make_artwork, make_names, make_record

RECORD = f"land.arcana.decks/deck/{UUID}"
IMAGE = "h900/major_arcana/00.jpg"


def make_scan(
    library: Path, folder: str, record: str | None = RECORD, identifier: str | None = None
) -> Path:
    """An installed deck that nobody else may have."""
    scan = library / folder
    if identifier is None:
        identifier = f"test.example/deck/{folder}"
    images = scan / "h900" / "major_arcana"
    images.mkdir(parents=True)
    Image.new("RGB", (450, 900), "#352717").save(images / "00.jpg")
    related = (
        f'related = [{{ rel = "record", target = "{record}" }}]\n' if record is not None else ""
    )
    (scan / "deck.toml").write_text(
        f'[deck]\nschema_version = "2.0"\nname = "{folder}"\nversion = "1"\n'
        f'identifier = "{identifier}"\n'
        f'attribution = "By the scanned artist"\nredistribution = "none"\n{related}'
    )
    return scan


@pytest.fixture
def library(tmp_path: Path) -> Path:
    d = tmp_path / "library"
    d.mkdir()
    return d


@pytest.fixture
def commercial(export: Path) -> Path:
    """The export, with a record that names no package: nobody has published one."""
    relation = f'    {{ rel = "surrogate_for", target = "{OPEN}" }},\n'
    make_record(export, manifest=MANIFEST.replace(relation, ""))
    return export


def decks(export: Path) -> list[Deck]:
    return [load_record(export / "records" / UUID[:2] / UUID)]


def test_a_scan_that_names_a_record_shows_its_art(commercial: Path, library: Path) -> None:
    make_scan(library, "scan")
    j = join(decks(commercial), None, library)
    art = j.art[UUID]
    assert art.large == {"major_arcana.00": f"/_/art/library/{UUID}/{IMAGE}"}
    assert art.large_size("major_arcana.00") == (450, 900)
    assert art.rights.attribution == "By the scanned artist"
    assert art.linked
    assert art.download is None
    assert not j.unused


def test_a_scan_can_be_the_package_a_record_names(export: Path, library: Path) -> None:
    make_scan(library, "scan", record=None, identifier=OPEN)
    assert UUID in join(decks(export), None, library).art


def test_the_library_fills_in_for_a_refused_package(
    export: Path, library: Path, tmp_path: Path
) -> None:
    make_scan(library, "scan")
    j = join(decks(export), make_artwork(tmp_path / "ref", redistribution="none"), library)
    assert j.art[UUID].linked
    assert not j.refused


def test_the_reference_package_wins(export: Path, library: Path, tmp_path: Path) -> None:
    make_scan(library, "scan")
    j = join(decks(export), make_artwork(tmp_path / "ref"), library)
    assert j.art[UUID].package == OPEN
    assert not j.art[UUID].linked
    assert "already has art" in j.unused["scan"]


def test_a_scan_that_cannot_be_shown_says_why(commercial: Path, library: Path) -> None:
    make_scan(library, "b-first")
    make_scan(library, "c-second")
    make_scan(library, "no-record", record=None)
    make_scan(library, "unknown", record="land.arcana.decks/deck/unknown")
    (make_scan(library, "artless") / "h900").rename(library / "moved")
    (make_scan(library, "broken") / "deck.toml").write_text("[deck")
    (make_scan(library, "disabled") / "deck.toml").rename(library / "disabled/deck.toml.off")
    j = join(decks(commercial), None, library)
    assert j.art[UUID].package == "test.example/deck/b-first"
    assert j.unused == {
        "artless": "no image root",
        "broken": "can't be read, or has no identifier",
        "c-second": "Test Deck already has art from test.example/deck/b-first",
        "no-record": "names no record",
        "unknown": "no such record: land.arcana.decks/deck/unknown",
    }


def test_build_cannot_be_given_a_library() -> None:
    assert "library" in inspect.signature(cli.serve).parameters
    assert "library" not in inspect.signature(cli.build).parameters


def test_serve_links_to_the_library_on_this_machine_only(
    commercial: Path, library: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    scan = make_scan(library, "scan")
    make_names(commercial)
    monkeypatch.chdir(tmp_path)
    seen: list[Path] = []

    class Server:
        def __init__(self: Self, address: tuple[str, int], handler: object) -> None:
            assert address[0] == "127.0.0.1"
            self.root = Path(getattr(handler, "keywords")["directory"])  # noqa: B009

        def serve_forever(self: Self) -> None:
            seen.append(self.root)
            assert not self.root.is_relative_to(tmp_path)
            root = self.root / f"1/_/art/library/{UUID}/h900"
            assert root.is_symlink()
            assert root.resolve() == (scan / "h900").resolve()
            raise KeyboardInterrupt

    monkeypatch.setattr(cli, "ThreadingHTTPServer", Server)
    assert cli.serve(input=commercial, library=library) == 0
    (root,) = seen
    assert not root.exists()
    assert (scan / IMAGE).is_file()  # cleaning up removes the link, not the scans
