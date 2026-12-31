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
from cardstock.commentary import read_commentaries
from cardstock.content import CONTENT, Content
from cardstock.curated import Curated, CuratedError, read_curated
from cardstock.inputs import read_export
from cardstock.look import Look
from cardstock.render import Site, SiteError

# Thumbnails from earlier builds
CACHE = Path(".cache/thumbnails")

app = App(help="Render a deck export into a static site.")

Input = Annotated[
    Path, Parameter(help="Export directory: tuckbox's records/, names.json and a SOURCE file")
]
Art = Annotated[Path | None, Parameter(help="A reference-decks checkout, for artwork")]
Esoterica = Annotated[
    Path | None,
    Parameter(help="Directory of the McElroy and Waite .toml files, for the card pages"),
]
CopyDir = Annotated[Path, Parameter(help="Directory of about.md, submit.md and curated.toml")]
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
        problem = f"{curated_file}: no such file, so no deck is featured"
        if strict:
            print(f"error: {problem}", file=sys.stderr)
            return 1
        print(f"warning: {problem}", file=sys.stderr)

    for uuid in curated.decks:
        if not any(d.uuid == uuid for d in export.decks):
            print(f"warning: {curated_file}: no deck {uuid} in {input}", file=sys.stderr)

    joined = join(list(export.decks), art)
    try:
        site = Site(export, joined, Content(copy), Look(look), curated, commentaries)
        pages = site.write(out, CACHE)
    except SiteError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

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


def _stamp(directory: Path) -> tuple[tuple[str, float], ...]:
    if not directory.is_dir():
        return ()

    return tuple(
        sorted(
            (p.name, p.stat().st_mtime)
            for p in directory.iterdir()
            if p.suffix in (".md", ".toml")
        )
    )


@app.command
def serve(
    *,
    input: Input = Path("inputs/tuckbox"),
    art: Art = None,
    copy: CopyDir = CONTENT,
    look: LookDir = None,
    esoterica: Esoterica = None,
    port: int = 8000,
) -> int:
    """Build into a temporary directory and serve it locally."""
    with tempfile.TemporaryDirectory(prefix="cardstock-") as tmp:
        root = Path(tmp)
        current = {"n": 0}

        def rebuild() -> bool:
            out = root / str(current["n"] + 1)
            if _build(input, art, copy, look, esoterica, out):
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
