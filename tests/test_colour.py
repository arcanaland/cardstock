import pytest

from cardstock.colour import Band, compress, deck_hue, gradient, hue_key, oklch, pooled


def test_oklch_of_white_and_black() -> None:
    assert pytest.approx(1, abs=1e-4) == oklch("#ffffff").L
    assert pytest.approx(0, abs=1e-4) == oklch("#ffffff").C
    assert pytest.approx(0, abs=1e-4) == oklch("#000000").L


def test_oklch_hue_of_red() -> None:
    red = oklch("#ff0000")
    assert pytest.approx(0.628, abs=1e-3) == red.L
    assert red.h == pytest.approx(29.2, abs=0.1)


def test_greys_sort_after_colours_light_to_dark() -> None:
    order = pooled([Band("#000000", 1), Band("#ff0000", 1), Band("#ffffff", 1)])
    assert [b.hex for b in order] == ["#ff0000", "#ffffff", "#000000"]
    assert hue_key(oklch("#808080")) > 1000


def test_compress_keeps_weight_and_caps_length() -> None:
    bands = [Band("#ff0000" if i % 2 else "#0000ff", 1) for i in range(500)]
    out = compress(bands, 10)
    assert len(out) <= 11
    assert sum(b.weight for b in out) == pytest.approx(500)


def test_gradient_has_hard_stops() -> None:
    g = gradient([Band("#ff0000", 1), Band("#0000ff", 3)])
    assert g == "linear-gradient(90deg,#ff0000 0.00% 25.00%,#0000ff 25.00% 100.00%)"


def test_a_grey_deck_sorts_after_a_red_one() -> None:
    assert deck_hue([Band("#ff0000", 1)]) < deck_hue([Band("#777777", 1)])
