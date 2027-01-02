"""The YouTube channels of the creators whose videos we show."""

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


class ChannelsError(Exception):
    """A channels.toml that can't be used."""


@dataclass(frozen=True, slots=True)
class Channel:
    handle: str  # with its @
    channel: str  # the ID, which stays the same when the handle changes

    def __post_init__(self) -> None:
        if not re.fullmatch(r"@[\w.·-]+", self.handle):
            raise ValueError(f"{self.handle!r} is not a handle")
        if not re.fullmatch(r"UC[A-Za-z0-9_-]{22}", self.channel):
            raise ValueError(f"{self.channel!r} is not a channel's ID")

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/channel/{self.channel}"


type Channels = Mapping[str, Channel]  # by the ID of a video


def read_channels(path: Path) -> Channels:
    """The channels in a file, or none without the file."""
    channels: dict[str, Channel] = {}
    if not path.is_file():
        return channels
    try:
        for video, entry in tomllib.loads(path.read_text()).items():
            channels[video] = Channel(**entry)
    except (ValueError, TypeError) as e:
        raise ChannelsError(f"{path}: {e}") from e
    return channels
