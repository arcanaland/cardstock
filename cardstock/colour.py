"""What the page computes from palettes: OKLCH, the hue sort, pooled strips, deck hue.

Ported from the deck page workbench's JavaScript. None of it is stored in the export: it all
follows from `palette` and `palette_weights`, so it is the renderer's to compute.
"""

import math
from collections.abc import Iterable
from dataclasses import dataclass

# Below this OKLCH chroma an entry counts as grey, and sorts after the chromatic ones
GREY_CHROMA = 0.035
# A deck whose chroma-weighted mean hue is weaker than this sorts with the greys
DECK_GREY_CHROMA = 0.012


@dataclass(frozen=True)
class Oklch:
    L: float
    C: float
    h: float


@dataclass(frozen=True)
class Band:
    """A coloured stripe: its colour and its share of the row."""

    hex: str
    weight: float


def _rgb(hex_: str) -> tuple[float, float, float]:
    n = int(hex_.lstrip("#"), 16)
    return ((n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255)


def _lin(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else float(((c + 0.055) / 1.055) ** 2.4)


def _enc(c: float) -> float:
    return 12.92 * c if c <= 0.0031308 else 1.055 * float(max(0.0, c) ** (1 / 2.4)) - 0.055


def _hex(rgb: Iterable[float]) -> str:
    return "#" + "".join(f"{round(max(0.0, min(1.0, x)) * 255):02x}" for x in rgb)


def oklch(hex_: str) -> Oklch:
    r, g, b = (_lin(c) for c in _rgb(hex_))
    l_ = math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m_ = math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s_ = math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    L = 0.2104542553 * l_ + 0.7936177850 * m_ - 0.0040720468 * s_
    A = 1.9779984951 * l_ - 2.4285922050 * m_ + 0.4505937099 * s_
    B = 0.0259040371 * l_ + 0.7827717662 * m_ - 0.8086757660 * s_
    return Oklch(L, math.hypot(A, B), (math.degrees(math.atan2(B, A)) + 360) % 360)


def hue_key(c: Oklch) -> float:
    """Chromatic entries by hue, then near-greys last, light to dark."""
    return 1000 + (1 - c.L) if c.C < GREY_CHROMA else c.h


def pooled(bands: Iterable[Band]) -> list[Band]:
    """Every band of every card given, hue-sorted. Each card's bands already sum to 1."""
    return sorted(bands, key=lambda b: hue_key(oklch(b.hex)))


def compress(bands: list[Band], n: int = 160) -> list[Band]:
    """A hue-sorted row merged to at most n segments of equal weight, averaged in linear light
    so merged segments keep their brightness. The index draws each row as one gradient."""
    if len(bands) <= n:
        return bands
    step = sum(b.weight for b in bands) / n
    out: list[Band] = []
    acc_w, acc = 0.0, [0.0, 0.0, 0.0]
    for b in bands:
        for i, v in enumerate(_rgb(b.hex)):
            acc[i] += _lin(v) * b.weight
        acc_w += b.weight
        if acc_w >= step:
            out.append(Band(_hex(_enc(v / acc_w) for v in acc), acc_w))
            acc_w, acc = 0.0, [0.0, 0.0, 0.0]
    if acc_w:
        out.append(Band(_hex(_enc(v / acc_w) for v in acc), acc_w))
    return out


def gradient(bands: list[Band], direction: str = "90deg") -> str:
    """A CSS linear-gradient with one hard-edged stop pair per band."""
    total = sum(b.weight for b in bands) or 1.0
    at, stops = 0.0, []
    for b in bands:
        start = at
        at += b.weight / total * 100
        stops.append(f"{b.hex} {start:.2f}% {at:.2f}%")
    return f"linear-gradient({direction},{','.join(stops)})"


def deck_hue(bands: Iterable[Band]) -> float:
    """A deck's place on the colour wheel: the chroma-weighted circular mean of its hues.

    A deck whose colours cancel out or are mostly grey sorts after the chromatic ones, light to
    dark.
    """
    x = y = lightness = total = 0.0
    for b in bands:
        c = oklch(b.hex)
        lightness += c.L * b.weight
        total += b.weight
        if c.C >= GREY_CHROMA:
            r = math.radians(c.h)
            x += math.cos(r) * b.weight * c.C
            y += math.sin(r) * b.weight * c.C
    if not total:
        return 1001.0
    chroma = math.hypot(x, y) / total
    hue = (math.degrees(math.atan2(y, x)) + 360) % 360
    return 1000 + (1 - lightness / total) if chroma < DECK_GREY_CHROMA else hue
