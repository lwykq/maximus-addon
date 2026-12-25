"""The add-on for the Claude app, asked over stdin and stdout like the Claude app does it. No window opens here."""

import base64
import datetime as dt
import json
import os
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
MANIFEST = json.loads((ROOT / "manifest.json").read_text("utf-8"))
sys.path[:0] = [str(SRC), str(ROOT / "tools")]


class PretendClaude:
    def __init__(self, data: Path, command: list[str] | None = None, wait: float = 60, around: dict | None = None, **env: str):
        self.program = subprocess.Popen(command or [sys.executable, str(SRC / "server.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        env={**(around or os.environ), "MAXIMUS_ADDON_DATA": str(data), "MAXIMUS_ADDON_NO_WINDOW": "1", **env})
        self.lines: queue.Queue = queue.Queue()
        self.number = 0
        threading.Thread(target=self._read, daemon=True).start()
        self.hello = self.ask("initialize", wait, protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "pretend-claude", "version": "1"})
        self.send({"method": "notifications/initialized"})

    def _read(self) -> None:
        for line in self.program.stdout:
            self.lines.put(json.loads(line))                      # anything else than JSON here would break the real one too

    def send(self, message: dict) -> None:
        self.program.stdin.write(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n")
        self.program.stdin.flush()

    def ask(self, method: str, wait: float = 30, **params) -> dict:
        self.number += 1
        self.send({"id": self.number, "method": method, "params": params})
        ends = time.monotonic() + wait
        while True:
            got = self.lines.get(timeout=max(0.01, ends - time.monotonic()))
            if got.get("id") == self.number:
                assert "error" not in got, got
                return got["result"]

    def use(self, tool: str, **args) -> tuple[str, bool, list]:
        got = self.ask("tools/call", name=tool, arguments=args)
        words = "\n".join(c["text"] for c in got["content"] if c["type"] == "text")
        return words, bool(got.get("isError")), [c for c in got["content"] if c["type"] == "image"]

    def close(self) -> None:
        self.program.stdin.close()
        self.program.wait(15)


@pytest.fixture
def claude(tmp_path):
    c = PretendClaude(tmp_path)
    yield c
    c.close()


def notes(data: Path):
    from store import Store
    return Store(data)


def until(what, seconds: float = 15):
    ends = time.monotonic() + seconds
    while not (got := what()) and time.monotonic() < ends:
        time.sleep(0.1)
    return got


def test_it_says_who_it_is_and_what_it_can_do(claude):
    assert claude.hello["serverInfo"]["name"] == "maximus"
    assert claude.hello["serverInfo"]["version"] == MANIFEST["version"]
    tools = {t["name"]: t for t in claude.ask("tools/list")["tools"]}
    assert set(tools) == {t["name"] for t in MANIFEST["tools"]}
    for t in tools.values():
        assert t["description"] and t["annotations"]["title"]
        assert {"readOnlyHint", "destructiveHint", "openWorldHint"} <= set(t["annotations"])
        assert t["annotations"]["openWorldHint"] is False


def test_nothing_that_moves_the_mouse_types_runs_things_or_goes_online():
    code = {f.name: f.read_text("utf-8") for f in SRC.iterdir() if f.is_file()}
    for name, text in code.items():
        for bad in ("SendInput", "mouse_event", "keybd_event", "SetCursorPos", "Clipboard", "shell=True", "os.system", "startfile", "eval(", "exec(",
                    "import socket", "urllib", "httpx", "requests", "fetch(", "http://", "https://"):
            assert bad not in text, f"{name} has {bad}"
    assert sum(text.count("Popen(") + text.count("subprocess.run(") for text in code.values()) == 1      # only the penguin's own window


def test_todos(claude):
    assert claude.use("add_todo", task="buy fish") == ("Added to-do #1.", False, [])
    assert "#1 buy fish" in claude.use("list_todos")[0]
    assert claude.use("finish_todo", id=1)[0] == "Done."
    assert "fish" not in claude.use("list_todos")[0]
    assert claude.use("finish_todo", id=77)[1]


def test_a_reminder_pops_up_once_and_stays_until_it_is_read(claude, tmp_path):
    words, wrong, _ = claude.use("remind_me", about="pizza", in_minutes=0.02)
    assert not wrong and "#1" in words
    store = notes(tmp_path)
    assert until(lambda: (store.note("penguin") or {}).get("text") == "pizza")
    assert store.note("penguin")["sticky"]
    assert until(lambda: store.note("penguin_seen") == 1)
    time.sleep(1.5)
    assert store.note("penguin")["n"] == 1
    assert "pizza" not in claude.use("list_todos")[0]


def test_reminders_that_make_no_sense(claude):
    past = (dt.datetime.now() - dt.timedelta(hours=1)).isoformat(timespec="minutes")
    for args in ({}, {"in_minutes": 5, "at": "2099-01-01T10:00"}, {"at": past}, {"at": "tomorrow"}, {"in_minutes": -3}, {"in_minutes": 1e12}):
        assert claude.use("remind_me", about="x", **args)[1], args
    assert "Reminders:\nnone" in claude.use("list_todos")[0]


def test_cancel_a_reminder(claude):
    claude.use("remind_me", about="later", in_minutes=60)
    assert "later" in claude.use("list_todos")[0]
    assert claude.use("cancel_reminder", id=1)[0] == "Cancelled."
    assert "later" not in claude.use("list_todos")[0]
    assert claude.use("cancel_reminder", id=1)[1]


def test_a_reminder_missed_while_claude_was_closed(tmp_path):
    store = notes(tmp_path)
    store.run("INSERT INTO reminders(text,due) VALUES(?,?)", "call mum", time.time() - 7200)
    c = PretendClaude(tmp_path)
    assert until(lambda: "call mum (this was for" in (store.note("penguin") or {}).get("text", ""))
    c.close()


def test_two_copies_remind_once(tmp_path):
    store = notes(tmp_path)
    a, b = PretendClaude(tmp_path), PretendClaude(tmp_path)
    store.run("INSERT INTO reminders(text,due) VALUES(?,?)", "once", time.time())
    assert until(lambda: store.note("penguin_seen"))
    time.sleep(2.5)
    assert store.note("penguin")["n"] == 1 and store.note("penguin")["text"] == "once"
    a.close(), b.close()


def test_the_penguin_comes_and_goes(claude, tmp_path):
    assert claude.use("show_penguin", text="Hello!") == ("The penguin is on the screen.", False, [])
    assert there(tmp_path)
    assert claude.use("hide_penguin") == ("The penguin is gone.", False, [])
    assert until(lambda: not there(tmp_path))
    assert claude.use("hide_penguin")[1] is False                 # he isn't there, and that is fine


def test_the_penguin_leaves_with_claude(tmp_path):
    c = PretendClaude(tmp_path)
    c.use("show_penguin")
    assert there(tmp_path)
    c.program.kill()                                              # the hard way
    assert until(lambda: not there(tmp_path), 6)


def there(data: Path) -> bool:
    code = "import sys; sys.path.insert(0, sys.argv[1]); from home import taken; print(taken())"
    env = {**os.environ, "MAXIMUS_ADDON_DATA": str(data)}
    return subprocess.run([sys.executable, "-c", code, str(SRC)], capture_output=True, text=True, env=env).stdout.strip() == "True"


def test_look_and_stats(claude):
    words, wrong, pictures = claude.use("look_at_screen")
    if wrong:
        pytest.skip(f"no screen to look at here: {words}")
    raw = base64.b64decode(pictures[0]["data"])
    assert raw[:2] == b"\xff\xd8" and len(pictures[0]["data"]) < 1_000_000
    assert pictures[0]["mimeType"] == "image/jpeg" and "App in front" in words
    assert len(base64.b64decode(claude.use("look_at_screen", box=[0, 0, 0.3, 0.3])[2][0]["data"])) > 500
    assert claude.use("look_at_screen", box=[0.5, 0.5, 0.5, 0.5])[1]
    assert claude.use("look_at_screen", screen=9)[1]
    stats = json.loads(claude.use("computer_stats")[0])
    assert stats["ram"]["total_gb"] > 0 and stats["apps_using_most_memory"]


def test_with_looking_turned_off_there_is_no_picture(tmp_path):
    c = PretendClaude(tmp_path, MAXIMUS_ADDON_SCREEN="false")
    words, wrong, pictures = c.use("look_at_screen")
    assert wrong and not pictures and "turned looking at the screen off" in words
    c.close()


# -- the file people download -------------------------------------------------------------------
def test_the_manifest_follows_the_official_rules():
    """The rules of version 0.3, from github.com/modelcontextprotocol/mcpb. A name it doesn't know would make the Claude app refuse the file."""
    known = {"$schema", "manifest_version", "name", "display_name", "version", "description", "long_description", "author", "repository", "homepage",
             "documentation", "support", "icon", "icons", "screenshots", "localization", "server", "tools", "tools_generated", "prompts",
             "prompts_generated", "keywords", "license", "privacy_policies", "compatibility", "user_config", "_meta"}
    assert set(MANIFEST) <= known and {"name", "version", "description", "author", "server"} <= set(MANIFEST)
    assert MANIFEST["manifest_version"] == "0.3"
    assert set(MANIFEST["author"]) <= {"name", "email", "url"} and set(MANIFEST["repository"]) == {"type", "url"}
    assert set(MANIFEST["server"]) == {"type", "entry_point", "mcp_config"} and MANIFEST["server"]["type"] == "binary"
    assert set(MANIFEST["server"]["mcp_config"]) <= {"command", "args", "env", "platform_overrides"}
    assert all(set(t) == {"name", "description"} for t in MANIFEST["tools"])
    assert set(MANIFEST["compatibility"]) <= {"claude_desktop", "platforms", "runtimes"}


def test_there_is_nothing_to_fill_in():
    for option in MANIFEST["user_config"].values():
        assert {"type", "title", "description"} <= set(option) <= {"type", "title", "description", "required", "default", "multiple", "sensitive", "min", "max"}
        assert option["required"] is False and "default" in option


def test_nothing_private_is_on_the_page():
    import pack
    assert pack.check() == []
    for text in ("mail me at someone" + "@somewhere.com", "C:" + "\\Users\\somebody\\x", "ghp_" + "a" * 24, pack.getpass.getuser()):
        assert pack.private("x", text), "the check missed something"


def test_the_download_never_has_the_name_of_who_built_it(monkeypatch):
    import pack
    part = b"built in Users\\somebody\\x and Users\\" + pack.ROBOT.encode() + b"\\x"
    for user, found in (("somebody", True), ("someoneelse", False), (pack.ROBOT, False)):
        monkeypatch.setattr(pack.getpass, "getuser", lambda: user)
        assert bool(pack.inside("x", part)) is found, user
    assert pack.inside("x", pack.socket.gethostname().encode())


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """Unpacked like the Claude app does it, in a folder with a space in its name."""
    import shutil
    import zipfile
    if not shutil.which("uv"):
        pytest.skip("this needs uv")
    import pack
    folder = tmp_path_factory.mktemp("installed") / "Claude Extensions" / "maximus"
    with zipfile.ZipFile(pack.pack(tmp_path_factory.mktemp("file") / "Maximus.mcpb")) as z:
        z.extractall(folder)
    return folder


# All that the Claude app passes on, and a PATH without Python, uv or Node.
BARE = {k: v for k, v in os.environ.items() if k.upper() in {
    "APPDATA", "HOMEDRIVE", "HOMEPATH", "LOCALAPPDATA", "PROCESSOR_ARCHITECTURE", "SYSTEMDRIVE", "SYSTEMROOT", "TEMP", "USERNAME", "USERPROFILE"}}
BARE["PATH"] = os.path.join(os.environ.get("SYSTEMROOT", "C:\\Windows"), "System32")


def test_the_download_works_on_a_computer_without_python(installed, tmp_path):
    def real(text: str) -> str:
        return text.replace("${__dirname}", str(installed)).replace("${user_config.screen}", "true")
    how = MANIFEST["server"]["mcp_config"]
    assert (installed / MANIFEST["icon"]).is_file() and (installed / MANIFEST["server"]["entry_point"]).is_file()
    command, extra = [real(how["command"]), *map(real, how["args"])], {k: real(v) for k, v in how["env"].items()}

    where = subprocess.run([command[0], "-c", "import sys, mcp, PIL; print(*sys.path, mcp.__file__, sep='\\n'); import window, webview.platforms.winforms"], capture_output=True, text=True, env=BARE)
    assert where.returncode == 0, where.stderr
    assert all(str(installed).lower() in line.lower() for line in where.stdout.splitlines()), where.stdout    # nothing from another Python

    c = PretendClaude(tmp_path, command, around=BARE, **extra)
    assert {t["name"] for t in c.ask("tools/list")["tools"]} == {t["name"] for t in MANIFEST["tools"]}
    assert c.use("add_todo", task="it works")[0] == "Added to-do #1."
    assert json.loads(c.use("computer_stats")[0])["ram"]["total_gb"] > 0
    assert c.use("show_penguin", text="Hello!")[1] is False
    c.close()
    assert until(lambda: not there(tmp_path))
