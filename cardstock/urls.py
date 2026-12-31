"""Where things are: the site's own pages, and tuckbox's releases."""

SITE = "https://decks.arcana.land"
TUCKBOX = "https://github.com/arcanaland/tuckbox"


def card_url(key: str) -> str:
    """major_arcana.00 -> /major/00/"""
    arcana, _, rest = key.partition("_arcana.")
    return f"/{arcana}/{rest.replace('.', '/')}/"


def canonical_url(path: str) -> str:
    """The address of a page's file: /major/00/index.html -> https://.../major/00/"""
    return f"{SITE}/{path.lstrip('/').removesuffix('index.html')}"


def release_url(tag: str) -> str:
    """The whole database, as released."""
    return f"{TUCKBOX}/releases/download/{tag}/tuckbox-{tag}.tar.gz"


def record_url(tag: str, uuid: str) -> str:
    """A deck's record on GitHub, as released."""
    return f"{TUCKBOX}/blob/{tag}/records/{uuid[:2]}/{uuid}/deck.toml"
