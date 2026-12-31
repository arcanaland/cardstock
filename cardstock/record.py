"""A deck's deck.toml as highlighted HTML."""

import re
from collections.abc import Collection
from itertools import groupby

from markupsafe import Markup, escape
from pygments.lexers.configs import TOMLLexer
from pygments.token import Comment, Keyword, Name, Operator, Punctuation, _TokenType

FILE = "deck.toml"

# Everything else is a value, or a quoted key
CLASSES = (
    (Comment, "c"),
    (Keyword.Constant, None),  # true and false
    (Keyword, "t"),  # a table's header
    (Name, "k"),
    (Operator, "p"),
    (Punctuation, "p"),
)
WEB = re.compile(r"https?://\S+")


def _class(kind: _TokenType) -> str | None:
    return next((name for within, name in CLASSES if kind in within), None)


def _linked(text: str, cards: Collection[str]) -> Markup:
    if text in cards:
        return Markup('<a href="#{}">{}</a>').format(text, text)
    if WEB.fullmatch(text):
        return Markup('<a href="{}" rel="noopener">{}</a>').format(text, text)
    return escape(text)


def highlight(source: str, cards: Collection[str] = ()) -> Markup:
    """The file, with links to its URLs and to those of its cards that the page shows."""
    out = []
    tokens = TOMLLexer(stripnl=False, ensurenl=False).get_tokens(source)
    for name, run in groupby(tokens, key=lambda token: _class(token[0])):
        if name is None:
            out.append(Markup("").join(_linked(text, cards) for _, text in run))
        else:
            text = "".join(text for _, text in run)
            out.append(Markup('<span class="{}">{}</span>').format(name, text))
    return Markup("").join(out)
