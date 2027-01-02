from pathlib import Path

import pytest

from cardstock.channels import Channel, ChannelsError, read_channels
from cardstock.content import CONTENT

ID = "UC" + "a" * 22


def test_the_sites_own_file_is_valid() -> None:
    assert read_channels(CONTENT / "channels.toml")


def test_no_file_is_no_channels(tmp_path: Path) -> None:
    assert read_channels(tmp_path / "channels.toml") == {}


def test_read_channels(tmp_path: Path) -> None:
    path = tmp_path / "channels.toml"
    path.write_text(f'[_2dXBt6U_d0]\nhandle = "@cave"\nchannel = "{ID}"\n')
    assert read_channels(path) == {"_2dXBt6U_d0": Channel("@cave", ID)}


@pytest.mark.parametrize(
    "entry",
    [
        f'handle = "cave"\nchannel = "{ID}"',
        f'handle = "NA"\nchannel = "{ID}"',  # what yt-dlp prints for a missing value
        'handle = "@cave"\nchannel = "NA"',
        'handle = "@cave"',
        f'handle = "@cave"\nchannel = "{ID}"\nname = "Cave"',
        "not toml",
    ],
)
def test_a_bad_file_says_which(tmp_path: Path, entry: str) -> None:
    path = tmp_path / "channels.toml"
    path.write_text(f"[creator-vid]\n{entry}\n")
    with pytest.raises(ChannelsError, match=r"channels\.toml: "):
        read_channels(path)
