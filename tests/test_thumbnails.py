from pathlib import Path

import pytest
from PIL import Image

from cardstock import thumbnails


def picture(path: Path, size: tuple[int, int], color: str = "#f8e450") -> Path:
    Image.new("RGB", size, color).save(path)
    return path


@pytest.mark.parametrize(
    ("size", "expected"),
    [((600, 1200), (240, 480)), ((240, 480), (240, 480)), ((50, 100), (50, 100))],
)
def test_a_thumbnail_is_scaled_down_and_never_up(
    tmp_path: Path, size: tuple[int, int], expected: tuple[int, int]
) -> None:
    source, target = picture(tmp_path / "a.png", size), tmp_path / "out" / "a.webp"
    thumbnails.write({target: source}, None)
    with Image.open(target) as image:
        assert (image.format, image.size) == ("WEBP", expected)


def test_transparency_is_kept(tmp_path: Path) -> None:
    source, target = tmp_path / "a.png", tmp_path / "a.webp"
    Image.new("RGBA", (300, 600), (255, 0, 0, 0)).save(source)
    thumbnails.write({target: source}, None)
    with Image.open(target) as image:
        assert image.mode == "RGBA"


def test_the_cache_is_reused_until_the_image_changes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    made: list[Path] = []
    make = thumbnails.make

    def counted(source: Path, target: Path) -> None:
        made.append(source)
        make(source, target)

    monkeypatch.setattr(thumbnails, "make", counted)
    source, target, cache = tmp_path / "a.png", tmp_path / "a.webp", tmp_path / "cache"
    picture(source, (300, 600))
    thumbnails.write({target: source}, cache)
    thumbnails.write({target: source}, cache)
    assert len(made) == 1
    picture(source, (300, 600), "#352717")
    thumbnails.write({target: source}, cache)
    assert len(made) == 2
    assert len(list(cache.iterdir())) == 2


def test_an_unreadable_image_fails_the_build(tmp_path: Path) -> None:
    source = tmp_path / "a.jpg"
    source.write_bytes(b"not an image")
    with pytest.raises(OSError, match="cannot identify"):
        thumbnails.write({tmp_path / "a.webp": source}, tmp_path / "cache")
