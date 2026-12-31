"""The look every Arcana Land site shares."""

import shutil
from pathlib import Path

from markupsafe import Markup

LOOK_CSS = ("fonts.css", "tokens.css", "footer.css", "swirl.css")
SWIRL_JS = "swirl.js"


class Look:
    """The files of the shared look, as far as they're there."""

    def __init__(self, directory: Path | None) -> None:
        self.directory = directory
        footer = directory / "footer.html" if directory is not None else None
        self.footer = (
            Markup(footer.read_text()) if footer is not None and footer.is_file() else ""
        )
        self.css = tuple(
            name for name in LOOK_CSS if directory is not None and (directory / name).is_file()
        )
        self.swirl = (
            directory is not None
            and "swirl.css" in self.css
            and (directory / SWIRL_JS).is_file()
        )

    def copy_into(self, assets: Path) -> None:
        """The stylesheets this site links, the fonts they load, and the swirl; nothing else."""
        if self.directory is None:
            return

        (assets / "look").mkdir(parents=True)

        for name in self.css:
            shutil.copy2(self.directory / name, assets / "look" / name)

        if self.swirl:
            shutil.copy2(self.directory / SWIRL_JS, assets / "look" / SWIRL_JS)

        if (self.directory / "fonts").is_dir():
            shutil.copytree(self.directory / "fonts", assets / "look" / "fonts")
