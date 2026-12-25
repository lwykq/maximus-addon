"""To-dos, reminders, and the notes the server and the penguin leave each other. One small file on this computer."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any

from home import DATA

SCHEMA = """
CREATE TABLE IF NOT EXISTS todos(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, done INTEGER DEFAULT 0, created REAL);
CREATE TABLE IF NOT EXISTS reminders(id INTEGER PRIMARY KEY AUTOINCREMENT, text TEXT, due REAL, fired INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS notes(key TEXT PRIMARY KEY, value TEXT);
"""


class Store:
    def __init__(self, folder: Path = DATA):
        folder.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.db = sqlite3.connect(folder / "maximus.db", check_same_thread=False, timeout=10)
        self.db.row_factory = sqlite3.Row
        with self._lock:
            self.db.executescript(SCHEMA)

    def run(self, sql: str, *args: Any) -> int:
        """The new number after an INSERT, otherwise how many rows it changed."""
        with self._lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur.lastrowid if sql.startswith("INSERT") else cur.rowcount

    def all(self, sql: str, *args: Any) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self.db.execute(sql, args).fetchall()]

    def note(self, key: str) -> Any:
        rows = self.all("SELECT value FROM notes WHERE key=?", key)
        return json.loads(rows[0]["value"]) if rows else None

    def leave(self, key: str, value: Any) -> None:
        self.run("INSERT OR REPLACE INTO notes VALUES(?,?)", key, json.dumps(value))
