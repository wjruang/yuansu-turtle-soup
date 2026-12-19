"""SQLite 存储：单文件、逻辑分表，题目与知识卡互不覆盖。"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent.parent
_data_dir = os.getenv("DATA_DIR", "data")
DATA_DIR = Path(_data_dir)
if not DATA_DIR.is_absolute():
    DATA_DIR = BASE_DIR / DATA_DIR
DB_PATH = DATA_DIR / "app.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id TEXT PRIMARY KEY,
    data TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published',
    version INTEGER NOT NULL DEFAULT 1,
    content_hash TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS question_versions (
    question_id TEXT NOT NULL,
    version INTEGER NOT NULL,
    data TEXT NOT NULL,
    archived_at TEXT NOT NULL,
    PRIMARY KEY (question_id, version)
);
CREATE TABLE IF NOT EXISTS element_cards (
    key TEXT PRIMARY KEY,
    symbol TEXT NOT NULL,
    atomic_number INTEGER NOT NULL UNIQUE,
    name TEXT NOT NULL,
    period INTEGER,
    group_num INTEGER,
    block TEXT,
    category TEXT,
    data TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'published',
    version INTEGER NOT NULL DEFAULT 1,
    content_hash TEXT NOT NULL DEFAULT '',
    updated_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS element_card_versions (
    card_key TEXT NOT NULL,
    version INTEGER NOT NULL,
    data TEXT NOT NULL,
    archived_at TEXT NOT NULL,
    updated_by TEXT,
    PRIMARY KEY (card_key, version)
);
CREATE TABLE IF NOT EXISTS progress (
    player_id TEXT NOT NULL,
    question_id TEXT NOT NULL,
    data TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (player_id, question_id)
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    type TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS idempotency (
    key TEXT PRIMARY KEY,
    response TEXT NOT NULL,
    status INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_questions_status ON questions(status);
CREATE INDEX IF NOT EXISTS idx_progress_player ON progress(player_id);
"""


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def loads(text: str) -> Any:
    return json.loads(text)


def content_hash(obj: Any) -> str:
    return hashlib.sha256(dumps(obj).encode("utf-8")).hexdigest()


def write_event(conn: sqlite3.Connection, etype: str, payload: dict, now: str) -> int:
    cur = conn.execute(
        "INSERT INTO events (type, payload, created_at) VALUES (?, ?, ?)",
        (etype, json.dumps(payload, ensure_ascii=False), now),
    )
    return int(cur.lastrowid)
