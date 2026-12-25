"""Makes the one file people download: dist/Maximus.mcpb. It has everything inside, Python too, so nothing else gets downloaded.

    uv run python tools/pack.py [where to put it]

It needs Windows, and Python 3.12 from python.org or uv. Only files named here go in, plus Python and the parts in uv.lock.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(sys.argv[1]) if __name__ == "__main__" and len(sys.argv) > 1 else ROOT / "dist" / "Maximus.mcpb"
OURS = ["manifest.json", "icon.png", "LICENSE", *(f"src/{n}" for n in (
    "computer.py", "home.py", "penguin.py", "screen.py", "server.py", "store.py", "window.py", "penguin.html", "face.js"))]

PYTHON = ["python.exe", "python3.dll", "python312.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"]
# Makes this Python look only at its own folder, whatever else is installed on the computer.
PATHS = "Lib\nDLLs\n..\\src\nimport site\n"
NOT_LIB = {"test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "venv", "pydoc_data", "site-packages", "__pycache__"}
NOT_DLL = re.compile(r"_test.*|_ctypes_test.*|_tkinter.*|tcl.*|tk.*|zlib1.*|_msi.*|.*\.(?:ico|cat|pdb)")
NOT_PARTS = {"__pycache__", "pythonwin", "win32com", "win32comext", "isapi", "adodbapi", "pip", "_virtualenv.py", "_virtualenv.pth",
             "PyWin32.chm"}

PRIVATE = {
    "a key or token": r"sk-ant-[\w-]{8}|sk-[A-Za-z0-9]{20}|xai-[A-Za-z0-9]{16}|gh[pousr]_[A-Za-z0-9]{20}|github_pat[_]|AKIA[0-9A-Z]{16}|-----BEGI[N] [A-Z ]*PRIVATE",
    "an email address": r"[\w.+-]+@(?!example\.)[\w-]+\.(?:com|net|org|me|io|dev)\b",
    "a home folder": r"[A-Za-z]:[\\/]+Users[\\/]+(?!me\b)\w+|/Users/(?!me\b)\w+|/home/(?!me\b)\w+",
    "this computer or its user": rf"(?i)\b(?:{re.escape(getpass.getuser())}|{re.escape(socket.gethostname())})\b",
}
# The user on GitHub's build computers. Some parts were built there by their makers, so they have that name in them. It's nobody's name.
ROBOT = "runner" + "admin"
PICTURES = (".png", ".jpg", ".gif")
NOT_PUBLIC = {".git", ".venv", "dist", "__pycache__", ".pytest_cache"}


def private(name: str, text: str) -> list[str]:
    """Where something personal seems to be. Never says what it is."""
    return [f"{name}:{n} looks like {what}" for n, line in enumerate(text.splitlines(), 1)
            for what, pattern in PRIVATE.items() if re.search(pattern, line)]


def inside(name: str, data: bytes) -> list[str]:
    """Python and the parts are not ours, so there only this computer's own folder and name count."""
    low, user = data.lower(), getpass.getuser().lower()
    folders = () if user == ROBOT else (f"users\\{user}", f"users/{user}", f"users\\\\{user}")
    mine = (*folders, socket.gethostname().lower())
    return [f"{name} has this computer's folder or name in it"] if any(m.encode(how) in low for m in mine for how in ("utf-8", "utf-16-le")) else []


def check() -> list[str]:
    """Looks at everything that will be on the page, not only at what goes in the download."""
    wrong = [f"{name} is missing" for name in OURS if not (ROOT / name).is_file()]
    for file in sorted(ROOT.rglob("*")):
        name = file.relative_to(ROOT)
        if file.is_file() and not NOT_PUBLIC & set(name.parts) and file.suffix not in PICTURES:
            wrong += private(name.as_posix(), file.read_text("utf-8", errors="replace"))
    for file in (ROOT / "src").iterdir():
        if file.is_file() and f"src/{file.name}" not in OURS:
            wrong.append(f"src/{file.name} isn't in the list")
    if wrong:
        return wrong
    version = json.loads((ROOT / "manifest.json").read_text("utf-8"))["version"]
    if tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]["version"] != version:
        wrong.append("pyproject.toml has another version than manifest.json")
    if f'VERSION = "{version}"' not in (ROOT / "src" / "server.py").read_text("utf-8"):
        wrong.append("server.py has another version than manifest.json")
    return wrong


def parts(folder: Path) -> Path:
    """Exactly what uv.lock says, without the things that are only for testing."""
    env = {**os.environ, "UV_PROJECT_ENVIRONMENT": str(folder)}
    subprocess.run(["uv", "sync", "--frozen", "--no-dev", "--quiet", "--python", sys.executable], cwd=ROOT, env=env, check=True)
    return folder / "Lib" / "site-packages"


def pack(out: Path = OUT) -> Path:
    if sys.platform != "win32" or sys.version_info[:2] != (3, 12) or sys.maxsize < 2**32:
        sys.exit("This needs Windows and the 64-bit Python 3.12")
    if wrong := check():
        sys.exit("Nothing was packed:\n  " + "\n  ".join(wrong))
    base = Path(sys.base_prefix)
    files: dict[str, bytes | Path] = {name: ROOT / name for name in OURS}
    files |= {f"python/{name}": base / name for name in PYTHON}
    files["python/python312._pth"] = PATHS.encode()

    def folder(source: Path, target: str, skip) -> None:
        for file in source.rglob("*"):
            name = file.relative_to(source)
            if file.is_file() and not skip(name):
                files[f"{target}/{name.as_posix()}"] = file

    folder(base / "Lib", "python/Lib", lambda n: n.parts[0] in NOT_LIB or "__pycache__" in n.parts)
    folder(base / "DLLs", "python/DLLs", lambda n: bool(NOT_DLL.fullmatch(n.name)))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        folder(parts(Path(temp) / "parts"), "python/Lib/site-packages", lambda n: bool(NOT_PARTS & set(n.parts)))
        ready = {name: what if isinstance(what, bytes) else what.read_bytes() for name, what in files.items()}
        if wrong := [w for name, data in ready.items() for w in inside(name, data)]:
            sys.exit("Nothing was packed:\n  " + "\n  ".join(wrong))
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w") as z:
            for name in sorted(ready, key=lambda n: (n != "manifest.json", n)):
                info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, ready[name])
    print(f"Made {out.name}: {len(files)} files, {out.stat().st_size / 1e6:.1f} MB")
    return out


if __name__ == "__main__":
    pack(OUT)
