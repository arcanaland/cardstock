"""names.json: the decks' paths, and _redirects."""

import re
from pathlib import Path

import pytest

from cardstock.arcana import PackageError
from cardstock.inputs import read_export
from cardstock.render import SiteError
from tests.conftest import UUID, make_names, make_record
from tests.test_render import build

OLD = "11111111-1111-4111-8111-111111111111"
GONE = "22222222-2222-4222-8222-222222222222"


def redirects(export: Path, tmp_path: Path) -> list[str]:
    """The lines for pages. Each has another for the deck.toml beside it."""
    lines = (build(export, tmp_path, None) / "_redirects").read_text().splitlines()
    assert lines.pop() == "/submit /about/ 301"  # the only one that isn't a deck's
    pages, files = lines[::2], lines[1::2]
    assert files == [
        f"{path}/deck.toml {page}deck.toml {status}"
        for path, page, status in (line.split() for line in pages)
    ]
    return pages


def test_a_deck_is_at_its_name(export: Path, tmp_path: Path) -> None:
    make_names(export)
    out = build(export, tmp_path, None)
    assert (out / "test-deck" / "index.html").is_file()
    assert not (out / "id").exists()
    index = (out / "index.html").read_text()
    assert 'href="/test-deck/"' in index
    assert "/id/" not in index
    page = (out / "test-deck" / "index.html").read_text()
    assert f'data-copy="https://decks.arcana.land/id/{UUID}"' in page
    assert redirects(export, tmp_path) == [f"/id/{UUID} /test-deck/ 301"]


def test_without_names_a_deck_is_at_its_uuid(export: Path, tmp_path: Path) -> None:
    out = build(export, tmp_path, None)
    assert (out / "id" / UUID / "index.html").is_file()
    assert not (out / "_redirects").exists()


def test_a_retitled_deck_redirects_from_its_old_name(export: Path, tmp_path: Path) -> None:
    make_names(export, decks={UUID: "new"}, names={"old": UUID, "new": UUID})
    assert redirects(export, tmp_path) == [f"/id/{UUID} /new/ 301", "/old /new/ 301"]


def test_a_merged_record_redirects_from_its_uuid_and_name(export: Path, tmp_path: Path) -> None:
    make_names(export, names={"test-deck": UUID, "twin": UUID}, merged={OLD: UUID})
    assert redirects(export, tmp_path) == [
        f"/id/{UUID} /test-deck/ 301",
        f"/id/{OLD} /test-deck/ 301",
        "/twin /test-deck/ 301",
    ]


def test_a_withdrawn_record_has_no_redirect(export: Path, tmp_path: Path) -> None:
    make_names(
        export,
        names={"test-deck": UUID, "gone": GONE},
        merged={OLD: GONE},
        tombstones={GONE: "2026-12-27"},
    )
    assert redirects(export, tmp_path) == [f"/id/{UUID} /test-deck/ 301"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"format": "land.arcana.decks/names/2"}, "format 'land.arcana.decks/names/2'"),
        ({"decks": None}, "not a names file"),
        ({"decks": {}, "names": {}}, "no name in"),
        ({"decks": {UUID: "test-deck", OLD: "other"}}, f"no deck folder for {OLD}"),
        ({"names": {"lost": GONE}}, f"lost leads to {GONE}"),
        ({"merged": {OLD: GONE}}, f"{OLD} leads to {GONE}"),
        ({"decks": {UUID: "../up"}}, "can't be a path"),
        ({"decks": {UUID: "about"}}, "'about' is reserved"),
    ],
)
def test_names_that_do_not_fit_are_refused(
    export: Path, changes: dict[str, object], message: str
) -> None:
    make_names(export, **changes)
    with pytest.raises(PackageError, match=re.escape(message)):
        read_export(export)


def test_two_decks_cannot_share_a_name(export: Path) -> None:
    make_record(export, OLD)
    make_names(export, decks={UUID: "same", OLD: "same"})
    with pytest.raises(PackageError, match="same name"):
        read_export(export)


def test_every_root_directory_must_be_reserved(export: Path, tmp_path: Path) -> None:
    make_names(export, reserved=["about"])
    with pytest.raises(SiteError, match="wishlist"):
        build(export, tmp_path, None)
