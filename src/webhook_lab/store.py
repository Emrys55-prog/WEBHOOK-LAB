import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("""CREATE TABLE IF NOT EXISTS callbacks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        received_at TEXT NOT NULL,
        source TEXT NOT NULL,
        method TEXT NOT NULL,
        content_type TEXT,
        remote_addr TEXT,
        headers_json TEXT NOT NULL,
        payload_json TEXT NOT NULL,
        payload_bytes INTEGER NOT NULL,
        replay_count INTEGER NOT NULL DEFAULT 0
    )""")
    db.commit()
    return db


def save_callback(path: Path, *, source: str, method: str, content_type: str | None,
                  remote_addr: str | None, headers: dict[str, str], payload: Any,
                  payload_bytes: int) -> dict[str, Any]:
    now = datetime.now(timezone.utc).isoformat()
    with connect(path) as db:
        cur = db.execute("INSERT INTO callbacks(received_at,source,method,content_type,remote_addr,headers_json,payload_json,payload_bytes) VALUES(?,?,?,?,?,?,?,?)",
                          (now, source, method, content_type, remote_addr,
                           json.dumps(headers), json.dumps(payload, ensure_ascii=False), payload_bytes))
        row_id = cur.lastrowid
    return get_callback(path, row_id)


def list_callbacks(path: Path, limit: int = 100) -> list[dict[str, Any]]:
    with connect(path) as db:
        rows = db.execute("SELECT * FROM callbacks ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [_row(row) for row in rows]


def get_callback(path: Path, callback_id: int) -> dict[str, Any] | None:
    with connect(path) as db:
        row = db.execute("SELECT * FROM callbacks WHERE id=?", (callback_id,)).fetchone()
    return _row(row) if row else None


def mark_replayed(path: Path, callback_id: int) -> None:
    with connect(path) as db:
        db.execute("UPDATE callbacks SET replay_count=replay_count+1 WHERE id=?", (callback_id,))


def clear_callbacks(path: Path) -> int:
    with connect(path) as db:
        cur = db.execute("DELETE FROM callbacks")
        return cur.rowcount


def _row(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["headers"] = json.loads(item.pop("headers_json"))
    item["payload"] = json.loads(item.pop("payload_json"))
    return item
