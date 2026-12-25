"""Where the add-on keeps its things, and the note that says the penguin is already there."""

from __future__ import annotations

import msvcrt
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Not in the add-on's own folder, because the Claude app replaces that with every update.
DATA = Path(os.environ.get("MAXIMUS_ADDON_DATA") or Path.home() / ".maximus-addon")


class Only:
    """Makes sure there is one penguin, even when the Claude app starts the add-on twice."""

    def __init__(self) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        self._file = open(DATA / "penguin.lock", "a+b")

    def take(self) -> bool:
        try:
            self._file.seek(0)
            msvcrt.locking(self._file.fileno(), msvcrt.LK_NBLCK, 1)
            return True
        except OSError:
            return False

    def close(self) -> None:
        """Lets go of it too."""
        self._file.close()


def taken() -> bool:
    only = Only()
    try:
        return not only.take()
    finally:
        only.close()
