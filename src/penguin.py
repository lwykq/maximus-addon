"""The penguin himself: a small see-through window on top of everything, with a speech bubble when he has something to say.

server.py starts him. What he should do is in the store, and he writes back there when he has done it. He leaves when nobody
needs him any more, or when the Claude app closes.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import traceback

from home import HERE, Only
from screen import real_pixels
from store import Store


class Body:
    """What the user can do to him. On its own it draws nothing, which is all the tests need."""

    def __init__(self) -> None:
        self.read = threading.Event()     # the bubble was clicked away
        self.sent_off = threading.Event()  # he was closed by the user
        self.over = threading.Event()     # the Claude app is gone

    def say(self, text: str, sticky: bool) -> None:
        pass

    def live(self, life) -> None:
        life()


class Window(Body):
    def __init__(self) -> None:
        super().__init__()
        from window import Glass
        page = (HERE / "penguin.html").read_text("utf-8").replace("/*face.js*/", (HERE / "face.js").read_text("utf-8"))
        self.glass = Glass(page, Clicks(self))

    def live(self, life) -> None:
        def begin() -> None:
            try:
                self.glass.prepare()
                life()
            finally:
                self.glass.window.destroy()
        import webview
        webview.start(begin)

    def say(self, text: str, sticky: bool) -> None:
        side = self.glass.put(*self.glass.rect(), "talking" if text else "alone")
        self.glass.window.evaluate_js(f"say({json.dumps(text)}, {json.dumps(sticky)}, {json.dumps(side)})")
        self.glass.show()


class Clicks:
    """What the page can call."""

    def __init__(self, body: Body) -> None:
        self._body = body

    def read(self) -> None:
        self._body.read.set()

    def away(self) -> None:
        self._body.sent_off.set()


def life(store: Store, body: Body) -> None:
    lines: list[str] = []
    sticky, until, seen = False, 0.0, store.note("penguin_seen") or 0
    while not body.over.is_set():
        wish = store.note("penguin") or {"n": 0, "stay": False, "text": "", "sticky": False}
        if wish["n"] > seen:
            if wish["text"]:
                kept = lines if sticky else []                    # a reminder nobody has read yet stays above the new words
                lines, sticky = [*kept, wish["text"]], bool(kept) or wish["sticky"]
                until = time.monotonic() + max(6, len(wish["text"]) / 12)
            elif not wish["stay"]:
                lines = []
            body.say("\n".join(lines), sticky)
            seen = wish["n"]
            store.leave("penguin_seen", seen)
        elif lines and (body.read.is_set() or not sticky and time.monotonic() > until):
            lines, sticky = [], False
            body.say("", False)
        body.read.clear()
        if body.sent_off.is_set():
            store.leave("penguin", {**wish, "stay": False})
            return
        if not wish["stay"] and not lines:
            return
        time.sleep(0.2)


def main() -> None:
    only = Only()
    if not only.take():
        return
    real_pixels()
    went_well = []
    try:
        body = Body() if os.environ.get("MAXIMUS_ADDON_NO_WINDOW") else Window()

        def until_claude_closes() -> None:
            sys.stdin.buffer.read()
            body.over.set()
            time.sleep(3)
            os._exit(0)                   # he was stuck
        threading.Thread(target=until_claude_closes, daemon=True).start()
        body.live(lambda: went_well.append(life(Store(), body)))
    except Exception:
        traceback.print_exc()             # it ends up in the Claude app's log
    only.close()
    sys.stderr.flush()
    os._exit(0 if went_well else 1)       # Python would wait for helper threads that never end


if __name__ == "__main__":
    main()
