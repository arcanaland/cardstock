import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from markupsafe import Markup, escape

from cardstock.strings import STRINGS

CONTENT = Path(__file__).resolve().parent.parent / "content"

# Mark for text a human still has to write.
TAG = "clank" + "ertext"

# A comment, which vanishes, or a tagged note (the group), which shows as a placeholder
_MARK = re.compile(rf"<!--[\s\S]*?-->|<{TAG}>([\s\S]*?)</{TAG}>")
# A paragraph of its own that the build fills in, e.g. {{ database-download }}
_SLOT = re.compile(r"\{\{\s*([\w-]+)\s*\}\}")
NO_SLOTS: Mapping[str, Markup] = MappingProxyType({})
_FRONTMATTER = re.compile(r"\A---\n([\s\S]*?)\n---\n")


def placeholder(text: str) -> Markup:
    return Markup('<span class="ph">[{}]</span>').format(text)


def _emph(t: str) -> str:
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(^|[^\w*])[*_]([^*_\s][^*_]*?)[*_](?![\w*])", r"\1<em>\2</em>", t)


class _Stash:
    def __init__(self) -> None:
        self.parts: list[str] = []

    def keep(self, html: str) -> str:
        self.parts.append(html)
        return f"\0{len(self.parts) - 1}\0"

    def code(self, m: re.Match[str]) -> str:
        return self.keep(f"<code>{m.group(1)}</code>")

    def link(self, m: re.Match[str]) -> str:
        text, url = m.group(1), m.group(2)
        rel = ' rel="noopener"' if re.match(r"https?:", url) else ""
        return self.keep(f'<a href="{url}"{rel}>{_emph(text)}</a>')

    def restore(self, t: str) -> str:
        return re.sub(r"\0(\d+)\0", lambda m: self.parts[int(m.group(1))], t)


def inline(src: str) -> Markup:
    out = []

    for i, part in enumerate(_MARK.split(src)):
        if i % 2:
            out.append(str(placeholder(part.strip())) if part else "")
            continue
        stash = _Stash()
        t = re.sub(r"`([^`]+)`", stash.code, str(escape(part)))
        t = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", stash.link, t)
        out.append(stash.restore(_emph(t)))

    return Markup("".join(out))


def _list(block: str, marker: str, tag: str) -> str | None:
    lines = block.split("\n")
    if not re.match(marker, lines[0]):
        return None
    items: list[str] = []

    for line in lines:
        if re.match(marker, line):
            items.append(re.sub(marker, "", line, count=1))
        else:
            items[-1] += " " + line.strip()

    return f"<{tag}>" + "".join(f"<li>{inline(x)}</li>" for x in items) + f"</{tag}>"


@dataclass(frozen=True)
class Prose:
    title: str | None
    html: Markup


def markdown(src: str, slots: Mapping[str, Markup] = NO_SLOTS) -> Prose:
    src = src.replace("\r", "")
    meta: dict[str, str] = {}
    m = _FRONTMATTER.match(src)
    if m:
        for line in m.group(1).split("\n"):
            kv = re.match(r"^(\w+):\s*(.*)$", line)
            if kv:
                meta[kv.group(1)] = kv.group(2).strip()
        src = src[m.end() :]
    src = re.sub(r"^(#{1,6} .*)$", r"\n\1\n", src, flags=re.MULTILINE)
    html = []
    for block in (b.strip() for b in re.split(r"\n\s*\n", src)):
        if not block:
            continue
        slot = _SLOT.fullmatch(block)
        if slot:
            key = slot.group(1)
            html.append(slots.get(key, placeholder(f"unknown slot {key}")))
            continue
        h = re.match(r"^(#{1,6})\s+(.*)$", block)
        if h:
            n = min(3, max(2, len(h.group(1))))
            html.append(f"<h{n}>{inline(h.group(2))}</h{n}>")
            continue
        lst = _list(block, r"^\s*[-*]\s+", "ul") or _list(block, r"^\s*\d+[.)]\s+", "ol")
        if lst is not None:
            html.append(lst)
            continue
        if block.startswith(">"):
            quote = re.sub(r"^>\s?", "", block, flags=re.MULTILINE).replace("\n", " ")
            html.append(f"<blockquote><p>{inline(quote)}</p></blockquote>")
            continue
        p = str(inline(block.replace("\n", " "))).strip()
        if p:
            html.append(f"<p>{p}</p>")
    return Prose(meta.get("title"), Markup("\n".join(html)))


class Content:
    """The site's human-written words."""

    def __init__(
        self, directory: Path | None = CONTENT, strings: dict[str, str] = STRINGS
    ) -> None:
        self.directory = directory
        self._strings = strings

    def string(self, key: str) -> Markup:
        """A short string as inline HTML. A blank one renders nothing."""
        return Markup(str(inline(self._strings[key])).strip())

    def label(self, key: str) -> str:
        """A short string as plain text, for an attribute (aria-label, title, placeholder)."""
        return self.string(key).striptags()

    def page(self, name: str, slots: Mapping[str, Markup] = NO_SLOTS) -> Prose:
        path = None if self.directory is None else self.directory / f"{name}.md"
        if path is None or not path.is_file():
            return Prose(None, Markup("<p>{}</p>").format(placeholder(f"missing {name}.md")))
        return markdown(path.read_text(), slots)
