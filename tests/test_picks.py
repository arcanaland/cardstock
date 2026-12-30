from pathlib import Path

import pytest

from cardstock.content import CONTENT
from cardstock.picks import GuestVideo, Picks, PicksError, read_picks

A = "11111111-1111-4111-8111-111111111111"
B = "22222222-2222-4222-8222-222222222222"
VIDEO = 'youtube_id = "abcdefghi-1"\ncreator = "A"\nchannel = "https://example.com/a"\n'


def read(tmp_path: Path, text: str) -> Picks:
    path = tmp_path / "decks.toml"
    path.write_text(text)
    return read_picks(path)


def test_the_sites_own_picks_are_valid() -> None:
    picks = read_picks(CONTENT / "decks.toml")
    assert picks.card_pages is not None
    assert picks.featured


def test_picks(tmp_path: Path) -> None:
    text = f'card_pages = "{A}"\nfeatured = ["{B}", "{A}"]\n[guest_videos.{B}]\n{VIDEO}'
    picks = read(tmp_path, text)
    guest = GuestVideo("abcdefghi-1", "A", "https://example.com/a")
    assert picks == Picks(A, (B, A), {B: guest})
    assert picks.decks == (A, B)
    assert read(tmp_path, "") == Picks()


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("featured = ]", "line 1"),
        (f'fetured = ["{A}"]', "fetured"),
        (f'featured = "{A}"', "not a deck's UUID"),
        ("featured = [1]", "expected string"),
        ('card_pages = "thoth"', "'thoth' is not a deck's UUID"),
        (f"[guest_videos.thoth]\n{VIDEO}", "'thoth' is not a deck's UUID"),
        (f"[guest_videos.{A}]\n{VIDEO}title = 1", "title"),
        (f'[guest_videos.{A}]\nyoutube_id = "abcdefghi-1"', "creator"),
        (f"[guest_videos.{A}]\n{VIDEO.replace('-1', '')}", "not a YouTube video's ID"),
        (f"[guest_videos.{A}]\n{VIDEO.replace('"A"', '""')}", "no creator"),
        (f"[guest_videos.{A}]\n{VIDEO.replace('https', 'javascript')}", "not an https:// link"),
        ("guest_videos = 1", "items"),
    ],
)
def test_a_mistake_is_named(tmp_path: Path, text: str, problem: str) -> None:
    with pytest.raises(PicksError, match=r"decks\.toml: ") as e:
        read(tmp_path, text)
    assert problem in str(e.value)
