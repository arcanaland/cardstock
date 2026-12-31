import json
from pathlib import Path

import pytest
from PIL import Image

from cardstock.arcana import CANONICAL_CARDS
from cardstock.commentary import MCELROY, WAITE

UUID = "00000000-0000-4000-8000-000000000000"
OPEN = "test.example/deck/open"

MANIFEST = f"""\
[deck]
schema_version = "2.0"
name = "Test Deck"
identifier = "land.arcana.decks/deck/{UUID}"
version = "1"
artist = "A. Artist"
published_date = "1909-12"
license = "CC0-1.0"
rights_status = "https://creativecommons.org/publicdomain/mark/1.0/"
related = [
    {{ rel = "surrogate_for", target = "{OPEN}" }},
    {{ rel = "pattern", target = "land.arcana/pattern/rider-waite-smith" }},
]
links = [{{ rel = "buy", url = "https://www.example.com/buy" }}]
aspect_ratio = 0.57

[deck.content_rating."oars-1.1"]
violence_fantasy = "mild"

[cards."major_arcana.06"]
content_rating = {{ "oars-1.1" = {{ sex_nudity = "mild" }} }}
"""

SURROGATE = """\
palette = ["#f8e450", "#d1dbe4", "#352717"]
palette_weights = [0.5, 0.3, 0.2]
"""


def make_record(export: Path, uuid: str = UUID, manifest: str | None = None) -> Path:
    """A deck folder where tuckbox's build puts it."""
    record = export / "records" / uuid[:2] / uuid
    (record / "surrogate" / "major_arcana").mkdir(parents=True, exist_ok=True)
    (record / "deck.toml").write_text(manifest or MANIFEST.replace(UUID, uuid))
    (record / "surrogate" / "major_arcana" / "00.toml").write_text(SURROGATE)
    return record


def make_names(export: Path, **changes: object) -> Path:
    """The names.json tuckbox writes for one deck, with some of its keys changed."""
    document = {
        "format": "land.arcana.decks/names/1",
        "decks": {UUID: "test-deck"},
        "names": {"test-deck": UUID},
        "merged": {},
        "tombstones": {},
        "reserved": ["about", "id", "major", "minor", "submit", "wishlist"],
    }
    path = export / "names.json"
    path.write_text(json.dumps(document | changes))
    return path


def make_artwork(root: Path, redistribution: str | None = "full", images: bool = True) -> Path:
    """A reference-decks-shaped checkout holding one package with art."""
    pkg = root / "open"
    pkg.mkdir(parents=True)
    line = f'redistribution = "{redistribution}"\n' if redistribution is not None else ""
    (pkg / "deck.toml").write_text(
        f'[deck]\nschema_version = "2.0"\nname = "Open"\nidentifier = "{OPEN}"\n'
        f'version = "1"\nlicense = "CC0-1.0"\nattribution = "By A. Artist"\n{line}'
    )
    if images:
        for h in (100, 900):
            folder = pkg / f"h{h}" / "major_arcana"
            folder.mkdir(parents=True)
            Image.new("RGB", (h // 2, h), "#f8e450").save(folder / "00.jpg")
    return root


@pytest.fixture
def look(tmp_path: Path) -> Path:
    """A shared-look directory shaped like web's look/."""
    d = tmp_path / "look"
    (d / "fonts" / "forum").mkdir(parents=True)
    (d / "fonts" / "forum" / "forum.woff2").write_bytes(b"wOF2")
    for name in ("fonts.css", "tokens.css", "footer.css", "swirl.css", "zensical.css"):
        (d / name).write_text(f"/* {name} */")
    (d / "footer.html").write_text('<footer class="net">shared footer</footer>')
    (d / "swirl.js").write_text("")
    return d


@pytest.fixture
def export(tmp_path: Path) -> Path:
    d = tmp_path / "export"
    d.mkdir()
    make_record(d)
    (d / "SOURCE").write_text("abc1234\n")
    return d


def make_esoterica(directory: Path, **meta: str) -> Path:
    """The two sources, with a line or so for each of the 78 cards. `meta` changes McElroy's."""
    directory.mkdir(parents=True, exist_ok=True)
    pattern = "land.arcana/pattern/rider-waite-smith"

    def head(identifier: str, author: str, **changes: str) -> str:
        fields = {
            "schema_version": "1.0",
            "identifier": identifier,
            "name": f"{author}'s Book",
            "author": author,
            "license": "CC0-1.0",
            "redistribution": "full",
        } | changes
        lines = "".join(f'{k} = "{v}"\n' for k, v in fields.items())
        return f'[meta]\n{lines}related = [{{ rel = "pattern", target = "{pattern}" }}]\n'

    mcelroy, waite = head(MCELROY, "McElroy", **meta), head(WAITE, "Waite")
    for key in CANONICAL_CARDS:
        mcelroy += f"""
[card."{key}".passages]
keywords = ["one {key}", "two"]
light = "Light of {key}."
shadow = "Shadow of {key}."
questions = ["Why?", "How?"]
x_marseille_image = "Never shown."
[card."{key}".passages.advice]
work = "Work hard."
[card."{key}".symbols.a_slug]
label = "The Printed Heading"
text = "A symbol."
[card."{key}".correspondences]
number = 7
"""
        waite += f"""
[card."{key}".passages]
text = "First of {key}.\\n\\nSecond."
[card."{key}".passages.advice]
fortune_telling = "Upright."
[card."{key}".passages.reversed.advice]
fortune_telling = "Turned."
"""
    mcelroy += '[group.suits.cups.passages]\ntheme = "Water things."\n'
    (directory / "mcelroy.toml").write_text(mcelroy)
    (directory / "waite.toml").write_text(waite)
    return directory


def make_full_deck(export: Path, reference: Path, uuid: str, slug: str, pattern: str) -> None:
    """A deck of all 78 cards, and its package with art."""
    target = f"test.example/deck/{slug}"
    manifest = MANIFEST.replace(UUID, uuid).replace(OPEN, target).replace("Test Deck", slug)
    record = make_record(
        export, uuid, manifest.replace("rider-waite-smith", pattern).split("[cards.")[0]
    )
    pkg = reference / slug
    pkg.mkdir(parents=True)
    (pkg / "deck.toml").write_text(
        f'[deck]\nschema_version = "2.0"\nname = "{slug}"\nidentifier = "{target}"\n'
        'version = "1"\nlicense = "CC0-1.0"\nattribution = "By A. Artist"\n'
        'redistribution = "full"\n'
    )
    for key in CANONICAL_CARDS:
        path = key.replace(".", "/")
        surrogate, image = record / "surrogate" / f"{path}.toml", pkg / "h10" / f"{path}.png"
        surrogate.parent.mkdir(parents=True, exist_ok=True)
        surrogate.write_text(SURROGATE)
        image.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (6, 10), "#f8e450").save(image)
