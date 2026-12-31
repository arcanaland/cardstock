"""Values as the pages write them."""

import re
from calendar import month_name
from urllib.parse import urlsplit

TRADITIONS = {
    "rider-waite-smith": "Waite-Smith",
    "thoth": "Thoth",
    "tarot-de-marseille": "Marseille",
}
# What each calls the two cards that they number differently, 8 and 11
SEATED_AT_8_AND_11 = {
    "rider-waite-smith": ("Strength", "Justice"),
    "tarot-de-marseille": ("Justice", "Strength"),
    "thoth": ("Adjustment", "Lust"),
}
NO_TRADITION = "Not recorded"
ROMAN_TENS = ("", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC")
ROMAN_ONES = ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")

# Follows the name of a variant that has the same name as its card
VARIANT_SUFFIX = "(alt)"

UNNAMED = "(unnamed)"


def numeral(number: str) -> str:
    if not re.fullmatch(r"[0-9]{1,2}", number):
        return number
    tens, ones = divmod(int(number), 10)
    return ROMAN_TENS[tens] + ROMAN_ONES[ones] or "0"


def year(date: str | None) -> str | None:
    m = re.match(r"\d{4}", date or "")
    return m.group(0) if m else None


def long_date(date: str | None) -> str | None:
    """1909-12 as December 1909 and 2023-12-01 as December 1, 2023. A year stays as it is."""
    m = re.fullmatch(r"(\d{4})-(0[1-9]|1[0-2])(?:-(\d{2}))?", date or "")
    if m is None:
        return date
    month = month_name[int(m[2])]
    return f"{month} {int(m[3])}, {m[1]}" if m[3] else f"{month} {m[1]}"


def tradition(pattern: str | None) -> str:
    key = (pattern or "").rsplit("/", 1)[-1]
    return TRADITIONS.get(key, key) if key else NO_TRADITION


def host(url: str) -> str:
    return re.sub(r"^www\.", "", urlsplit(url).hostname or url)
