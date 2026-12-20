"""Adam's copy: the prose pages and the short strings, read from a copy directory.

about.md and submit.md are prose pages (a frontmatter `title:` overrides the heading).
strings.md holds short strings under fixed `## key` headings. Nothing here writes words: a
missing file or key renders a visible TODO(adam) marker instead.

The Markdown is the workbench's small subset, ported: ## and ### headings, paragraphs, - and 1.
lists, > quotes, `code`, **strong**, *em* / _em_, [links](url). An HTML comment starting
"copy:" renders as a grey placeholder; any other comment is dropped.
"""

import re
from dataclasses import dataclass
from pathlib import Path

from markupsafe import Markup, escape

_COMMENT = re.compile(r"(<!--[\s\S]*?-->)")
_FRONTMATTER = re.compile(r"\A---\n([\s\S]*?)\n---\n")


def placeholder(text: str) -> Markup:
    return Markup('<span class="ph">[{}]</span>').format(text)


def todo(key: str) -> Markup:
    return placeholder(f"TODO(adam): {key}")


def _emph(t: str) -> str:
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(^|[^\w*])[*_]([^*_\s][^*_]*?)[*_](?![\w*])", r"\1<em>\2</em>", t)


class _Stash:
    """Holds finished HTML out of the way while the emphasis rules run over the rest."""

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
    for i, part in enumerate(_COMMENT.split(src)):
        if i % 2:
            m = re.fullmatch(r"<!--\s*(copy:[\s\S]*?)\s*-->", part)
            out.append(str(placeholder(m.group(1))) if m else "")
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


def markdown(src: str) -> Prose:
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


class Copy:
    """A copy directory. Every lookup that misses renders a TODO(adam) marker."""

    def __init__(self, directory: Path | None) -> None:
        self.directory = directory
        self._strings: dict[str, Markup] = {}
        text = self._read("strings.md")
        if text is not None:
            text = re.sub(r"<!--(?!\s*copy:)[\s\S]*?-->", "", text)
            for section in re.split(r"^## +", text, flags=re.MULTILINE)[1:]:
                key, _, rest = section.partition("\n")
                self._strings[key.strip()] = Markup(str(inline(" ".join(rest.split()))).strip())

    def _read(self, name: str) -> str | None:
        if self.directory is None:
            return None
        path = self.directory / name
        return path.read_text() if path.is_file() else None

    def string(self, key: str) -> Markup:
        """A short string as inline HTML. A key left blank renders nothing."""
        return self._strings.get(key, todo(key))

    def label(self, key: str) -> str:
        """A short string as plain text, for an attribute (aria-label, title, placeholder)."""
        if key in self._strings:
            return self._strings[key].striptags()
        return f"TODO(adam): {key}"

    def page(self, name: str) -> Prose:
        text = self._read(f"{name}.md")
        if text is None:
            return Prose(None, Markup("<p>{}</p>").format(todo(f"write {name}.md")))
        return markdown(text)
