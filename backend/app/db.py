"""SQLite-хранилище OmniDesk. Одна база, без ORM: проще разворачивать и читать."""
from __future__ import annotations

import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parent.parent / "data"))
DB_PATH = DATA_DIR / "omnidesk.sqlite3"

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS contacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT, phone TEXT, email TEXT, city TEXT,
    vip INTEGER DEFAULT 0, note TEXT DEFAULT '',
    tags TEXT DEFAULT '[]',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_contacts_phone ON contacts(phone);

CREATE TABLE IF NOT EXISTS identities (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id),
    channel TEXT NOT NULL, external_id TEXT NOT NULL, handle TEXT,
    UNIQUE(channel, external_id)
);

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id),
    channel TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ai',          -- ai | operator | closed | spam
    assignee TEXT,
    intent TEXT, sentiment REAL DEFAULT 0, urgency TEXT DEFAULT 'normal',
    state TEXT DEFAULT '{}',                    -- слоты диалога (замер, расчёт…)
    draft TEXT,                                 -- подсказка AI в режиме «Копилот»
    unread INTEGER DEFAULT 0,
    created_at TEXT NOT NULL, last_message_at TEXT NOT NULL,
    first_response_sec REAL, waiting_since TEXT,
    resolved_by TEXT, closed_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_conv_last ON conversations(last_message_at);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    direction TEXT NOT NULL,                    -- in | out | system
    author TEXT NOT NULL,                       -- client | ai | operator | system
    operator_name TEXT,
    text TEXT NOT NULL,
    meta TEXT DEFAULT '{}',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_msg_conv ON messages(conversation_id, id);

CREATE TABLE IF NOT EXISTS deals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    contact_id INTEGER NOT NULL REFERENCES contacts(id),
    conversation_id INTEGER REFERENCES conversations(id),
    title TEXT NOT NULL, stage TEXT NOT NULL DEFAULT 'new',
    amount INTEGER DEFAULT 0, source_channel TEXT,
    details TEXT DEFAULT '{}', crm_ref TEXT DEFAULT '{}',
    created_at TEXT NOT NULL, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    number TEXT UNIQUE NOT NULL, phone TEXT, client TEXT,
    status TEXT NOT NULL, items TEXT, eta TEXT, amount INTEGER
);

CREATE TABLE IF NOT EXISTS kb (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, body TEXT NOT NULL, tags TEXT DEFAULT '',
    hits INTEGER DEFAULT 0, updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS integration_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target TEXT NOT NULL, action TEXT NOT NULL,
    payload TEXT NOT NULL, status TEXT NOT NULL, response TEXT,
    created_at TEXT NOT NULL
);
"""


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: datetime | None = None) -> str:
    return (dt or now()).astimezone(timezone.utc).isoformat(timespec="seconds")


def parse_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)


def connect() -> sqlite3.Connection:
    global _conn
    with _lock:
        if _conn is None:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            _conn = sqlite3.connect(DB_PATH, check_same_thread=False, isolation_level=None)
            _conn.row_factory = sqlite3.Row
            _conn.execute("PRAGMA journal_mode=WAL")
            _conn.execute("PRAGMA foreign_keys=ON")
            _conn.executescript(SCHEMA)
        return _conn


def reset(path: Path | None = None) -> None:
    """Закрыть соединение и (опционально) удалить файл базы — для тестов и пересева демо."""
    global _conn, DB_PATH
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None
        if path is not None:
            DB_PATH = path
        for suffix in ("", "-wal", "-shm"):
            p = Path(str(DB_PATH) + suffix)
            if p.exists():
                p.unlink()


def q(sql: str, params: tuple | list = ()) -> list[dict]:
    with _lock:
        cur = connect().execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def one(sql: str, params: tuple | list = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None


def ex(sql: str, params: tuple | list = ()) -> int:
    with _lock:
        cur = connect().execute(sql, params)
        return cur.lastrowid


def j(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def unj(value, default=None):
    if value in (None, ""):
        return default
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


# ---------- настройки ----------
DEFAULT_SETTINGS = {
    "company": {
        "name": "Кухни «Дубрава»",
        "city": "Вологда",
        "assistant_name": "Алиса",
        "tone": "friendly",           # friendly | formal
    },
    "work_hours": {"start": 9, "end": 20, "tz_offset": 3, "days": [0, 1, 2, 3, 4, 5]},
    "channel_modes": {                 # auto — отвечает AI, copilot — только подсказка, off — сразу оператору
        "telegram": "auto", "vk": "auto", "whatsapp": "auto", "avito": "copilot",
        "instagram": "auto", "web": "auto", "email": "copilot",
    },
    "escalation": {
        "negative_threshold": -0.35,
        "keywords": ["юрист", "суд", "роспотребнадзор", "претензия", "возврат денег"],
        "min_confidence": 0.45,
        "vip_to_operator": True,
        "big_deal_amount": 400000,
    },
    "sla_minutes": 5,
    "ai_engine": "hybrid",             # rules | hybrid (rules + LLM для формулировок)
    "crm_target": "builtin",           # builtin | amocrm | bitrix24
    "operators": ["Анна Смирнова", "Игорь Белов"],
}


def get_setting(key: str):
    row = one("SELECT value FROM settings WHERE key=?", (key,))
    if row is None:
        return json.loads(json.dumps(DEFAULT_SETTINGS.get(key)))
    return unj(row["value"], DEFAULT_SETTINGS.get(key))


def set_setting(key: str, value) -> None:
    ex("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
       (key, j(value)))


def all_settings() -> dict:
    return {k: get_setting(k) for k in DEFAULT_SETTINGS}
