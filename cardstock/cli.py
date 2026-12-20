"""cardstock build | serve"""

import contextlib
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Annotated, override

from cyclopts import App, Parameter

from cardstock.arcana import PackageError
from cardstock.art import join
from cardstock.inputs import read_export
from cardstock.render import Look, Site
from cardstock.strings import Copy

app = App(help="Render a deck export into a static site.")

Input = Annotated[Path, Parameter(help="Export directory: *.tarotdeck and a SOURCE file")]
Art = Annotated[Path | None, Parameter(help="A reference-decks checkout, for artwork")]
CopyDir = Annotated[Path | None, Parameter(help="Directory of about.md, submit.md, strings.md")]
LookDir = Annotated[
    Path | None, Parameter(help="The shared look (web's look/): fonts, colours, the footer")
]
Cache = Annotated[Path, Parameter(help="Where unzipped packages are kept")]


def _build(
    input: Path, art: Path | None, copy: Path | None, look: Path | None, out: Path, cache: Path
) -> int:
    if art is not None and not art.is_dir():
        print(f"error: --art {art}: not a directory", file=sys.stderr)
        return 1
    if copy is not None and not copy.is_dir():
        print(
            f"warning: --copy {copy}: not a directory, so every string is a TODO",
            file=sys.stderr,
        )
    if look is not None and not (look / "tokens.css").is_file():
        print(f"error: --look {look}: no tokens.css", file=sys.stderr)
        return 1
    if look is None:
        print("warning: no --look, so no fonts, colours or footer", file=sys.stderr)
    try:
        export = read_export(input, cache)
    except PackageError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    joined = join(list(export.decks), art)
    pages = Site(export, joined, Copy(copy), Look(look)).write(out)
    names = {d.uuid: d.name for d in export.decks}
    for uuid, a in joined.art.items():
        print(f"art: {names[uuid]} <- {a.package} ({len(a.small)} images)")
    for uuid, why in joined.refused.items():
        print(f"art: {names[uuid]}: palettes only, {why}")
    print(f"{len(export.decks)} decks, {len(pages)} pages -> {out} (source: {export.source})")
    return 0


@app.command
def build(
    *,
    input: Input = Path("inputs/tuckbox"),
    art: Art = None,
    copy: CopyDir = None,
    look: LookDir = None,
    out: Path = Path("_site"),
    cache: Cache = Path(".cache/packages"),
) -> int:
    """Render the export into a static site."""
    return _build(input, art, copy, look, out, cache)


def _stamp(directory: Path | None) -> tuple[tuple[str, float], ...]:
    if directory is None or not directory.is_dir():
        return ()
    return tuple(sorted((p.name, p.stat().st_mtime) for p in directory.glob("*.md")))


@app.command
def serve(
    *,
    input: Input = Path("inputs/tuckbox"),
    art: Art = None,
    copy: CopyDir = None,
    look: LookDir = None,
    port: int = 8000,
    cache: Cache = Path(".cache/packages"),
) -> int:
    """Build into a temporary directory and serve it on 127.0.0.1, rebuilding when the copy
    changes."""
    with tempfile.TemporaryDirectory(prefix="cardstock-") as tmp:
        root = Path(tmp)
        current = {"n": 0}

        def rebuild() -> bool:
            out = root / str(current["n"] + 1)
            if _build(input, art, copy, look, out, cache):
                return False
            current["n"] += 1
            return True

        if not rebuild():
            return 1

        class Handler(SimpleHTTPRequestHandler):
            @override
            def translate_path(self, path: str) -> str:
                self.directory = str(root / str(current["n"]))
                return super().translate_path(path)

            @override
            def end_headers(self) -> None:
                self.send_header("Cache-Control", "no-store")
                super().end_headers()

        def watch() -> None:
            seen = _stamp(copy)
            while True:
                time.sleep(1)
                now = _stamp(copy)
                if now != seen:
                    seen = now
                    rebuild()

        threading.Thread(target=watch, daemon=True).start()
        server = ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=tmp))
        print(f"http://127.0.0.1:{port}/")
        with contextlib.suppress(KeyboardInterrupt):
            server.serve_forever()
    return 0


def main() -> None:
    sys.exit(app())
