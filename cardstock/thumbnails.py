"""Small copies of card art, made at build time."""

import hashlib
import shutil
import tempfile
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import PIL
from PIL import Image

# The tallest a thumbnail is shown is 205 CSS px, on the index
HEIGHT = 480
QUALITY = 80
SUFFIX = ".webp"

_SETTINGS = f"{HEIGHT} {QUALITY} {PIL.__version__}".encode()


def make(source: Path, target: Path) -> None:
    """Write a WebP copy at most HEIGHT px tall. A smaller image keeps its size."""
    with Image.open(source) as opened:
        image = opened.convert("RGBA" if opened.has_transparency_data else "RGB")
        profile = opened.info.get("icc_profile")

    if image.height > HEIGHT:
        width = max(1, round(image.width * HEIGHT / image.height))
        image = image.resize((width, HEIGHT), Image.Resampling.LANCZOS)

    image.save(target, "WEBP", quality=QUALITY, icc_profile=profile)


def _cached(source: Path, cache: Path) -> Path:
    """The thumbnail of an image, made unless the cache has it."""
    key = hashlib.sha256(_SETTINGS + b"\0" + source.read_bytes()).hexdigest()
    kept = cache / f"{key}{SUFFIX}"

    if not kept.is_file():
        # Renamed into place, so an interrupted build leaves no partial image
        with tempfile.TemporaryDirectory(dir=cache) as tmp:
            made = Path(tmp) / kept.name
            make(source, made)
            made.replace(kept)

    return kept


def write(thumbnails: Mapping[Path, Path], cache: Path | None) -> None:
    """Write every thumbnail, given as target -> source image."""
    if cache is not None:
        cache.mkdir(parents=True, exist_ok=True)

    def one(target: Path, source: Path) -> None:
        if cache is None:
            make(source, target)
        else:
            shutil.copyfile(_cached(source, cache), target)

    for directory in {target.parent for target in thumbnails}:
        directory.mkdir(parents=True, exist_ok=True)

    with ThreadPoolExecutor() as pool:
        # list() raises the first failure
        list(pool.map(one, thumbnails.keys(), thumbnails.values()))
