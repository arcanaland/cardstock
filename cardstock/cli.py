import contextlib
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Annotated, override

from cyclopts import App, Parameter

from cardstock.arcana import PackageError
from cardstock.art import join
from cardstock.channels import ChannelsError, read_channels
from cardstock.commentary import read_commentaries
from cardstock.content import CONTENT, Content
from cardstock.curated import Curated, CuratedError, read_curated
from cardstock.inputs import read_export
from cardstock.look import Look
from cardstock.pages.video import video, youtube_id
from cardstock.render import TOML_TYPE, Site, SiteError

# Thumbnails from earlier builds
CACHE = Path(".cache/thumbnails")

# Run in a tuckbox checkout, with the directory to write to added
TUCKBOX_BUILD = ("uv", "run", "--frozen", "tuckbox", "build", "--out")
VALID_RECORD = re.compile(r"^.*: version .*\n +valid: no diagnostics\n", re.MULTILINE)

app = App(help="Render a deck export into a static site.")

Input = Annotated[
    Path, Parameter(help="Export directory: tuckbox's records/, names.json and a SOURCE file")
]
Art = Annotated[Path | None, Parameter(help="A reference-decks checkout, for artwork")]
Esoterica = Annotated[
    Path | None,
    Parameter(help="Directory of the McElroy and Waite .toml files, for the card pages"),
]
Tuckbox = Annotated[
    Path | None,
    Parameter(help="A tuckbox checkout to build and watch, instead of --input"),
]
CopyDir = Annotated[
    Path, Parameter(help="Directory of about.md, curated.toml and channels.toml")
]
LookDir = Annotated[
    Path | None, Parameter(help="The shared look (web's look/): fonts, colours, the footer")
]


def _build(
    input: Path,
    art: Path | None,
    copy: Path,
    look: Path | None,
    esoterica: Path | None,
    out: Path,
    strict: bool = False,
) -> int:
    if art is not None and not art.is_dir():
        print(f"error: --art {art}: not a directory", file=sys.stderr)
        return 1

    if esoterica is not None and not esoterica.is_dir():
        print(f"error: --esoterica {esoterica}: not a directory", file=sys.stderr)
        return 1

    if not copy.is_dir():
        print(
            f"warning: --copy {copy}: not a directory, so its pages are empty",
            file=sys.stderr,
        )

    if look is not None and not (look / "tokens.css").is_file():
        print(f"error: --look {look}: no tokens.css", file=sys.stderr)
        return 1

    if look is None:
        print("warning: no --look, so no fonts, colours or footer", file=sys.stderr)
    try:
        export = read_export(input)
        commentaries = None if esoterica is None else read_commentaries(esoterica)
    except PackageError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    if export.names is None:
        problem = f"{input}: no names.json, so decks are at /id/<uuid>/"
        if strict:
            print(f"error: {problem}", file=sys.stderr)
            return 1
        print(f"warning: {problem}", file=sys.stderr)

    curated_file = copy / "curated.toml"
    curated = Curated()

    if curated_file.is_file():
        try:
            curated = read_curated(curated_file)
        except CuratedError as e:
            print(f"error: {e}", file=sys.stderr)
            return 1
    else:
        problem = f"{curated_file}: no such file, so the index has no videos"
        if strict:
            print(f"error: {problem}", file=sys.stderr)
            return 1
        print(f"warning: {problem}", file=sys.stderr)

    for uuid in curated.decks:
        if not any(d.uuid == uuid for d in export.decks):
            print(f"warning: {curated_file}: no deck {uuid} in {input}", file=sys.stderr)

    channels_file = copy / "channels.toml"
    try:
        channels = read_channels(channels_file)
    except ChannelsError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    joined = join(list(export.decks), art)
    try:
        site = Site(export, joined, Content(copy), Look(look), curated, commentaries, channels)
        pages = site.write(out, CACHE)
    except SiteError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    for d in export.decks:
        if d.uuid in curated.videos and video(d) is None:
            print(f"warning: {curated_file}: {d.name} has no video to play", file=sys.stderr)

    for d in export.decks:
        for v in d.videos:
            found = youtube_id(v.url)
            if v.posted_by == "creator" and found is not None and found not in channels:
                print(f"warning: {channels_file}: no {found}, for {d.name}", file=sys.stderr)

    names = {d.uuid: d.name for d in export.decks}

    for uuid, a in joined.art.items():
        print(f"art: {names[uuid]} <- {a.package} ({len(a.small)} images)")

    for uuid, why in joined.refused.items():
        print(f"art: {names[uuid]}: palettes only, {why}")

    print(f"{len(export.decks)} decks, {len(pages)} pages -> {out} (source: {export.source})")

    for page, keys in site.unwritten.items():
        level = "error" if strict else "warning"
        print(f"{level}: {page}: unwritten text: {', '.join(keys)}", file=sys.stderr)

    return 1 if strict and site.unwritten else 0


@app.command
def build(
    *,
    input: Input = Path("inputs/tuckbox"),
    art: Art = None,
    copy: CopyDir = CONTENT,
    look: LookDir = None,
    esoterica: Esoterica = None,
    out: Path = Path("_site"),
    strict: Annotated[
        bool, Parameter(help="Fail without names.json, or if a page shows a placeholder")
    ] = False,
) -> int:
    """Render the export into a static site."""
    return _build(input, art, copy, look, esoterica, out, strict)


type Stamp = tuple[tuple[str, float], ...]


def _stamp(files: Iterable[Path]) -> Stamp:
    found: list[tuple[str, float]] = []
    for p in files:
        with contextlib.suppress(FileNotFoundError):  # deleted since it was listed
            found.append((str(p), p.stat().st_mtime))
    return tuple(sorted(found))


def _copy_files(copy: Path) -> list[Path]:
    if not copy.is_dir():
        return []
    return [p for p in copy.iterdir() if p.suffix in (".md", ".toml")]


def _tuckbox_files(repo: Path) -> list[Path]:
    """What a tuckbox build reads."""
    return [repo / "decks.toml", repo / "merged.toml", *(repo / "records").rglob("*.toml")]


def _export_tuckbox(repo: Path, out: Path) -> bool:
    """Build a tuckbox checkout, uncommitted records included, into an export."""
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}  # ours, not tuckbox's
    done = subprocess.run(
        [*TUCKBOX_BUILD, str(out)],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode:
        print(VALID_RECORD.sub("", done.stdout) + done.stderr, file=sys.stderr, end="")
        print(f"error: {repo}: tuckbox build failed", file=sys.stderr)
        return False

    source = subprocess.run(
        ["git", "describe", "--always", "--dirty"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    (out / "SOURCE").write_text(source.stdout)
    return True


@dataclass
class PingPong:
    """Two directories that we ping pong the builds between."""

    live: Path
    spare: Path

    def rebuild(self, render: Callable[[Path], int]) -> bool:
        """Build into the spare and serve."""
        if render(self.spare):
            return False
        self.live, self.spare = self.spare, self.live
        return True


@app.command
def serve(
    *,
    input: Input = Path("inputs/tuckbox"),
    art: Art = None,
    copy: CopyDir = CONTENT,
    look: LookDir = None,
    esoterica: Esoterica = None,
    tuckbox: Tuckbox = None,
    port: int = 8000,
) -> int:
    """Build into a temporary directory and serve it locally."""
    if tuckbox is not None and not (tuckbox / "decks.toml").is_file():
        print(f"error: --tuckbox {tuckbox}: no decks.toml", file=sys.stderr)
        return 1

    with tempfile.TemporaryDirectory(prefix="cardstock-") as tmp:
        root = Path(tmp)
        site = PingPong(root / "ping", root / "pong")
        export = input if tuckbox is None else root / "tuckbox"

        def stamps() -> tuple[Stamp, Stamp]:
            records = () if tuckbox is None else _stamp(_tuckbox_files(tuckbox))
            return _stamp(_copy_files(copy)), records

        def rebuild() -> bool:
            return site.rebuild(lambda out: _build(export, art, copy, look, esoterica, out))

        seen = stamps()  # before the build, so an edit during it isn't missed

        if tuckbox is not None and not _export_tuckbox(tuckbox, export):
            return 1

        if not rebuild():
            return 1

        class Handler(SimpleHTTPRequestHandler):
            extensions_map = SimpleHTTPRequestHandler.extensions_map | {".toml": TOML_TYPE}

            @override
            def translate_path(self, path: str) -> str:
                self.directory = str(site.live)
                return super().translate_path(path)

            @override
            def end_headers(self) -> None:
                self.send_header("Cache-Control", "no-store")
                super().end_headers()

        def watch() -> None:
            last = seen
            while True:
                time.sleep(1)
                now = stamps()
                if now == last:
                    continue
                records_changed = now[1] != last[1]
                last = now
                if (
                    tuckbox is not None
                    and records_changed
                    and not _export_tuckbox(tuckbox, export)
                ):
                    continue  # keep serving the last good build
                rebuild()

        threading.Thread(target=watch, daemon=True).start()
        server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=tmp))
        print(f"http://127.0.0.1:{port}/")

        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()

    return 0


def main() -> None:
    sys.exit(app())
