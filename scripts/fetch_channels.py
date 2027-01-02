"""Look up who posted each creator's video with yt-dlp, and add them to channels.toml.

Only videos that aren't in the file are looked up. Delete an entry to look it up again.
"""

import subprocess
import sys
import tomllib
from pathlib import Path

from cardstock.channels import Channel, read_channels
from cardstock.content import CONTENT
from cardstock.pages.video import youtube_id

OUT = CONTENT / "channels.toml"
HEADER = "# Who posted each creator's video. Written by `just fetch-channels`\n"
YT_DLP = ("yt-dlp", "--ignore-config", "--no-playlist", "--skip-download")


def creators_videos(records: Path) -> list[str]:
    """The YouTube IDs of every creator's video in the records, once each."""
    found: dict[str, None] = {}
    for path in sorted(records.rglob("deck.toml")):
        app = tomllib.loads(path.read_text()).get("app", {})
        for v in app.get("land.arcana.decks", {}).get("videos", []):
            video = youtube_id(v["url"])
            if v["posted_by"] == "creator" and video is not None:
                found[video] = None
    return list(found)


def look_up(video: str) -> Channel:
    url = f"https://www.youtube.com/watch?v={video}"
    done = subprocess.run(
        [*YT_DLP, "--print", "%(uploader_id)s\t%(channel_id)s", url],
        stdout=subprocess.PIPE,  # its errors go to the terminal
        text=True,
        check=True,
    )
    handle, _, channel = done.stdout.strip().partition("\t")
    return Channel(handle, channel)


def main(records: Path) -> int:
    if not records.is_dir():
        print(f"error: {records}: not a directory", file=sys.stderr)
        return 1
    channels = dict(read_channels(OUT))
    videos = creators_videos(records)
    missing = [v for v in videos if v not in channels]
    print(f"{len(videos)} creators' videos, {len(missing)} to look up")

    failed = 0
    for video in missing:
        try:
            channels[video] = look_up(video)
        except (subprocess.CalledProcessError, ValueError) as e:
            print(f"error: {video}: {e}", file=sys.stderr)
            failed += 1
        else:
            print(f"{video}: {channels[video].handle}")

    if len(missing) > failed:
        entries = (
            f'\n[{video}]\nhandle = "{c.handle}"\nchannel = "{c.channel}"\n'
            for video, c in channels.items()
        )
        OUT.write_text(HEADER + "".join(entries))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
