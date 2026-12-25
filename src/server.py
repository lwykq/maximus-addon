"""Maximus as an add-on for the Claude app. The person's own Claude does the thinking, this only gives it a few abilities.

The Claude app starts this file and talks to it over stdin and stdout. Nothing here goes online, uses the mouse or
keyboard, or runs a command.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import json
import os
import subprocess
import sys
import time
from typing import Annotated, Any

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

import computer
import screen as eye
from home import HERE, taken
from store import Store

VERSION = "0.1.0"
TOO_BIG = 660_000                         # bytes. The Claude app refuses an answer of more than about 1 MB, and as text a picture grows by a third
LATE = 10 * 60
SCREEN_OFF = "The user turned looking at the screen off in the settings of this extension. Nothing was looked at. Don't look for another way."

store = Store()
may_look = os.environ.get("MAXIMUS_ADDON_SCREEN", "true").strip().lower() not in ("false", "0", "no", "off")


class Penguin:
    """He lives in a program of his own, because a window needs the main thread. They leave each other notes in the store."""

    def __init__(self) -> None:
        self.program: subprocess.Popen | None = None
        self.started = -1e9
        self.wait = 5.0                   # seconds until the next try, longer every time he fails to show up

    @staticmethod
    def wish() -> dict[str, Any]:
        return store.note("penguin") or {"n": 0, "stay": False, "text": "", "sticky": False}

    @staticmethod
    def seen() -> int:
        return store.note("penguin_seen") or 0

    def tell(self, text: str = "", stay: bool | None = None, sticky: bool = False) -> int:
        """stay = he remains when the words are gone. sticky = the words remain until the user clicks them away."""
        old = self.wish()
        if self.seen() < old["n"] and old["text"]:                # he didn't get to say the last thing yet
            text, sticky = f"{old['text']}\n{text}".strip(), sticky or old["sticky"]
        new = {"n": old["n"] + 1, "stay": old["stay"] if stay is None else stay, "text": text, "sticky": sticky}
        store.leave("penguin", new)
        self.keep()
        return new["n"]

    def keep(self) -> None:
        """Start him when he should be there and isn't."""
        wish = self.wish()
        if not wish["stay"] and not (wish["text"] and self.seen() < wish["n"]):
            return
        if self.program and self.program.poll() == 0:             # he came and went as he should
            self.wait = 5.0
        if (self.program and self.program.poll() is None) or time.monotonic() - self.started < self.wait or taken():
            return
        self.wait = min(self.wait * 2, 300)
        self.started = time.monotonic()
        self.program = subprocess.Popen([sys.executable, str(HERE / "penguin.py")], stdin=subprocess.PIPE,  # he leaves when this pipe closes
                                        stdout=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)

    async def did(self, n: int, seconds: float = 20) -> bool:
        """Wait until he really did it, so nobody is told he is there when he isn't."""
        ends = time.monotonic() + seconds
        while time.monotonic() < ends:
            if self.seen() >= n:
                return True
            self.keep()
            await asyncio.sleep(0.15)
        return False


penguin = Penguin()


def due_now() -> None:
    now, lines = time.time(), []
    for r in store.all("SELECT * FROM reminders WHERE fired=0 AND due<=? ORDER BY due", now):
        if store.run("UPDATE reminders SET fired=1 WHERE id=? AND fired=0", r["id"]):      # a second copy of the add-on may have been faster
            lines.append(r["text"] + (f" (this was for {day(r['due'])})" if now - r["due"] > LATE else ""))
    if lines:
        penguin.tell("\n".join(lines), sticky=True)


@contextlib.asynccontextmanager
async def running(_: MCPServer):
    async def watch() -> None:
        while True:
            try:
                due_now()
                penguin.keep()
            except Exception as exc:                              # one bad moment must not stop every later reminder
                print("maximus:", exc, file=sys.stderr)
            await asyncio.sleep(1)
    task = asyncio.create_task(watch())
    try:
        yield {}
    finally:
        task.cancel()


server = MCPServer("maximus", title="Maximus", version=VERSION, lifespan=running, log_level="WARNING", instructions=(
    "Maximus is a little emperor penguin on the user's computer. With these tools you can look at their screen, check how the "
    "computer is doing, keep their to-do list, set reminders that pop up on the screen, and let the penguin show up and say something. "
    "You can't click, type or open anything with them. Reminders only pop up while the Claude app is open, so say that once when you set one "
    "for much later."))


def tool(title: str, about: str, reads: bool = False, deletes: bool = False, same: bool = False):
    return server.tool(description=about, annotations=ToolAnnotations(
        title=title, read_only_hint=reads, destructive_hint=deletes, idempotent_hint=reads or same, open_world_hint=False), structured_output=False)


def day(when: float) -> str:
    return f"{dt.datetime.fromtimestamp(when):%A %d %B at %H:%M}"


# -- looking -------------------------------------------------------------------------------
@tool("Look at the screen", "See the user's screen right now. Use it when they ask about something they see. To read small text, zoom in with box. "
      "The Claude app itself may be in front of what they mean. If so, ask them to move it aside or to put it on another screen.", reads=True)
async def look_at_screen(
        screen: Annotated[int | None, Field(ge=0, le=9, description="Which screen, counting from 1. 0 shows all of them. Leave it out for the one in use")] = None,
        box: Annotated[list[float] | None, Field(min_length=4, max_length=4, description="[left, top, right, bottom], each from 0 to 1 as a part of the screen")] = None,
) -> list:
    if not may_look:
        raise ToolError(SCREEN_OFF)
    try:
        every = await asyncio.to_thread(eye.screens)
        which = list(range(1, len(every) + 1)) if screen == 0 else [screen or await asyncio.to_thread(eye.in_use, every)]
        out: list[Any] = []
        for n in which:
            out.append(Image(data=await asyncio.to_thread(eye.picture, n, box, TOO_BIG // len(which)), format="jpeg"))
            if len(every) > 1:
                out.append(f"Screen {n} of {len(every)}.")
    except ValueError as exc:                                     # no such screen, or a box that is too small
        raise ToolError(str(exc)) from exc
    except Exception as exc:
        raise ToolError(f"The picture didn't work: {exc}. The screen may be locked.") from exc
    _, title, program = await asyncio.to_thread(eye.front)
    return [*out, f"App in front: {title or 'unknown'} ({program or '?'})."]


@tool("Computer stats", "Processor, memory, graphics card, disk and the apps that use the most memory.", reads=True)
async def computer_stats() -> str:
    return json.dumps(await asyncio.to_thread(computer.stats))


# -- to-dos and reminders ----------------------------------------------------------------------
@tool("Add a to-do", "Add something to the user's to-do list.")
async def add_todo(task: Annotated[str, Field(min_length=1, max_length=500)]) -> str:
    return f"Added to-do #{store.run('INSERT INTO todos(text,created) VALUES(?,?)', task.strip(), time.time())}."


@tool("Tick off a to-do", "Tick off a to-do by its number.", same=True)
async def finish_todo(id: int) -> str:
    if not store.run("UPDATE todos SET done=1 WHERE id=?", id):
        raise ToolError("There is no to-do with that number.")
    return "Done."


@tool("Read to-dos and reminders", "Read the open to-dos and the reminders that are coming up, with their numbers.", reads=True)
async def list_todos() -> str:
    todos = [f"#{t['id']} {t['text']}" for t in store.all("SELECT * FROM todos WHERE done=0 ORDER BY id")]
    coming = [f"#{r['id']} {day(r['due'])}: {r['text']}" for r in store.all("SELECT * FROM reminders WHERE fired=0 ORDER BY due")]
    return "To-dos:\n" + ("\n".join(todos) or "none") + "\n\nReminders:\n" + ("\n".join(coming) or "none")


@tool("Set a reminder", "Set a reminder or timer that pops up on the user's screen. Give in_minutes or at, not both. It only pops up while the Claude "
      "app is open. If it was closed at that time, it comes as soon as the app opens again.")
async def remind_me(
        about: Annotated[str, Field(min_length=1, max_length=500, description="What to remind them of, in a few words")],
        in_minutes: Annotated[float | None, Field(gt=0, le=527_040)] = None,
        at: Annotated[str | None, Field(description="Their local time, like 2027-01-31T18:30")] = None,
) -> str:
    if (in_minutes is None) == (at is None):
        raise ToolError("Give either in_minutes or at.")
    if in_minutes is not None:
        due = time.time() + in_minutes * 60
    else:
        try:
            due = dt.datetime.fromisoformat(at).timestamp()
        except (ValueError, OSError, OverflowError):
            raise ToolError("at should look like 2027-01-31T18:30.") from None
        if due <= time.time():
            raise ToolError(f"That time has already passed. It is {day(time.time())} now.")
    number = store.run("INSERT INTO reminders(text,due) VALUES(?,?)", about.strip(), due)
    return f"Reminder #{number} is set for {day(due)}."


@tool("Cancel a reminder", "Cancel a reminder by its number.", deletes=True, same=True)
async def cancel_reminder(id: int) -> str:
    if not store.run("DELETE FROM reminders WHERE id=? AND fired=0", id):
        raise ToolError("There is no reminder with that number that is still to come.")
    return "Cancelled."


# -- the penguin -----------------------------------------------------------------------------------
@tool("Show the penguin", "Put the penguin in the corner of the user's screen, on top of their other windows. Give text to let him say it in a "
      "speech bubble. He stays until hide_penguin, or until the user closes him.", same=True)
async def show_penguin(text: Annotated[str, Field(max_length=280, description="What he says, in one or two short sentences")] = "") -> str:
    if not await penguin.did(penguin.tell(text.strip(), stay=True)):
        raise ToolError("The penguin didn't show up. Reminders can't pop up either as long as that is so.")
    return "The penguin is on the screen."


@tool("Hide the penguin", "Send the penguin away. He still comes back for a moment when a reminder is due.", same=True)
async def hide_penguin() -> str:
    there = taken()
    n = penguin.tell(stay=False)
    if there and not await penguin.did(n, 5):
        raise ToolError("The penguin didn't react. Closing the Claude app sends him away for sure.")
    return "The penguin is gone."


if __name__ == "__main__":
    eye.real_pixels()
    server.run("stdio")
